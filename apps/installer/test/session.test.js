import { describe, expect, it } from 'vitest'
import { AUTH_BASE, ApiError, changePassword, renew, resolveAuthBase, sessionRole, signIn, signOut, stepUp } from '../src/api.js'
import { fakeApi, pair } from './server.js'

describe('sign-in', () => {
  it('goes to the auth service with the fidelia product and the app chosen, and keeps the role', async () => {
    const calls = fakeApi({ 'POST /v1/login': () => [200, pair('agent')], 'POST /v1/logout': () => [204] })
    await signIn({ phone: '0700000004', password: 'pw-1', app: 'agent' })
    expect(calls[0].url).toBe(`${AUTH_BASE}/v1/login`)
    expect(calls[0].body).toEqual({ phone: '0700000004', password: 'pw-1', product: 'fidelia', app: 'agent' })
    expect(sessionRole()).toBe('agent')
    expect(sessionStorage.getItem('fidelia-installer-refresh')).toBe('refresh-agent')

    await signOut()
    expect(sessionRole()).toBe(null)
    expect(calls.at(-1)).toMatchObject({ path: '/v1/logout', body: { refresh_token: 'refresh-agent' } })
  })

  it('an admin needs the authenticator code: without one nothing is sent', async () => {
    const calls = fakeApi({})
    await expect(signIn({ phone: '0700000009', password: 'pw-1', app: 'admin' })).rejects.toThrow(/code/i)
    await expect(signIn({ phone: '0700000009', password: 'pw-1', app: 'admin', totp: '12' })).rejects.toThrow(/code/i)
    expect(calls).toEqual([])
  })

  it('an admin sends the code, and a super admin session is an admin session', async () => {
    const calls = fakeApi({ 'POST /v1/login': () => [200, pair('super_admin')] })
    await signIn({ phone: '0700000009', password: 'pw-1', app: 'admin', totp: '123456' })
    expect(calls[0].body).toEqual({ phone: '0700000009', password: 'pw-1', product: 'fidelia', app: 'admin', totp: '123456' })
    expect(sessionRole()).toBe('admin')
  })

  it('a refusal says why, in words', async () => {
    fakeApi({ 'POST /v1/login': () => [401, { detail: 'invalid_credentials' }] })
    await expect(signIn({ phone: '0700000004', password: 'bad', app: 'agent' })).rejects.toMatchObject({ message: 'Numéro ou mot de passe incorrect.' })
    fakeApi({ 'POST /v1/login': () => [403, { detail: 'no_access_to_app' }] })
    await expect(signIn({ phone: '0700000004', password: 'x', app: 'admin', totp: '123456' })).rejects.toMatchObject({ message: expect.stringMatching(/accès/) })
    expect(sessionRole()).toBe(null)
  })

  it('a temporary password opens no session until a new one is chosen', async () => {
    const calls = fakeApi({
      'POST /v1/login': () => [200, { ...pair('agent'), must_change_password: true }],
      'POST /v1/password/change': () => [204],
      'POST /v1/refresh': () => [200, pair('agent')],
    })
    expect(await signIn({ phone: '0700000004', password: 'temp-pw', app: 'agent' })).toEqual({ mustChangePassword: true })
    expect(sessionRole()).toBe(null)
    await changePassword('a-new-password-1')
    expect(calls.find((c) => c.path === '/v1/password/change').body).toEqual({ current_password: 'temp-pw', new_password: 'a-new-password-1' })
    expect(sessionRole()).toBe('agent')
  })

  it('never talks to the legacy sign-in', async () => {
    const calls = fakeApi({ 'POST /v1/login': () => [200, pair('agent')], 'POST /v1/refresh': () => [200, pair('agent')], 'POST /v1/logout': () => [204] })
    await signIn({ phone: '0700000004', password: 'pw-1', app: 'agent' })
    await renew()
    await signOut()
    expect(calls.filter((c) => c.path.startsWith('/api/auth'))).toEqual([])
  })
})

describe('session role', () => {
  it('is restored by a renewal after a reload', async () => {
    sessionStorage.setItem('fidelia-installer-refresh', 'refresh-old')
    const calls = fakeApi({ 'POST /v1/refresh': () => [200, pair('admin')] })
    expect(await renew()).toBe(true)
    expect(calls[0].url).toBe(`${AUTH_BASE}/v1/refresh`)
    expect(sessionRole()).toBe('admin')
  })

  it('is cleared when the renewal is refused', async () => {
    sessionStorage.setItem('fidelia-installer-refresh', 'refresh-revoked')
    fakeApi({ 'POST /v1/refresh': () => [401, { detail: 'invalid_refresh' }] })
    expect(await renew()).toBe(false)
    expect(sessionRole()).toBe(null)
    expect(sessionStorage.getItem('fidelia-installer-refresh')).toBe(null)
  })

  it('a 401 from the API after a refused renewal signs out', async () => {
    const calls = fakeApi({ 'POST /v1/login': () => [200, pair('admin')], 'GET /api/admin/venues': () => [401, { detail: 'expired' }], 'POST /v1/refresh': () => [401, {}] })
    await signIn({ phone: '0700000009', password: 'pw-1', app: 'admin', totp: '123456' })
    const { api } = await import('../src/api.js')
    await expect(api('/api/admin/venues')).rejects.toBeInstanceOf(ApiError)
    expect(sessionRole()).toBe(null)
    expect(calls.map((c) => c.path)).toEqual(['/v1/login', '/api/admin/venues', '/v1/refresh'])
  })
})

describe('step-up', () => {
  it('re-proves the password and the authenticator code at auth, and keeps the fresh token', async () => {
    const calls = fakeApi({
      'POST /v1/login': () => [200, pair('admin')],
      'POST /v1/step-up': () => [200, { access_token: 'access-fresh' }],
      'GET /api/admin/venues': () => [200, []],
    })
    await signIn({ phone: '0700000009', password: 'pw-1', app: 'admin', totp: '123456' })
    await stepUp('pw-1', '654321')
    expect(calls.at(-1)).toMatchObject({ path: '/v1/step-up', body: { password: 'pw-1', totp: '654321' } })
    const { api } = await import('../src/api.js')
    await api('/api/admin/venues')
  })
})

describe('configuration', () => {
  it('is required in a build: no address, no sign-in', () => {
    expect(resolveAuthBase({ VITE_AUTH_BASE: 'https://auth.example.invalid/' })).toBe('https://auth.example.invalid')
    expect(resolveAuthBase({ DEV: false })).toBe('')
    expect(resolveAuthBase({ DEV: true })).toBe('http://localhost:8080')
  })
})
