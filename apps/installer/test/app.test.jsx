import { render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import App from '../src/App.jsx'
import { fakeApi, pair } from './server.js'

function sessionAs(role, routes = {}) {
  sessionStorage.setItem('fidelia-installer-refresh', 'refresh')
  return fakeApi({ 'POST /v1/refresh': () => [200, pair(role)], ...routes })
}

describe('App', () => {
  it('shows a field agent only enrolment and their own shops', async () => {
    sessionAs('agent')
    render(<App />)
    expect(await screen.findByRole('link', { name: 'Inscrire un commerce' })).toBeTruthy()
    expect(screen.getByRole('link', { name: 'Mes commerces' })).toBeTruthy()
    for (const name of ['Commerces', 'Inscriptions', 'Utilisateurs', 'Erreurs des apps']) {
      expect(screen.queryByRole('link', { name })).toBe(null)
    }
    expect(screen.getByRole('heading', { name: 'Inscrire un commerce' })).toBeTruthy()
  })

  it('shows an admin every page, starting with the shops', async () => {
    sessionAs('admin', { 'GET /api/admin/venues': () => [200, []] })
    render(<App />)
    expect(await screen.findByRole('link', { name: 'Utilisateurs' })).toBeTruthy()
    expect(screen.queryByRole('link', { name: 'Mes commerces' })).toBe(null)
    expect(await screen.findByText('Aucun commerce.')).toBeTruthy()
  })

  it('asks a signed-out visitor to sign in', async () => {
    fakeApi({})
    render(<App />)
    expect(await screen.findByRole('button', { name: 'Se connecter' })).toBeTruthy()
    expect(screen.getByLabelText('Mot de passe')).toBeTruthy()
  })

  it('a build without the auth service address says so instead of showing a sign-in', async () => {
    vi.stubEnv('VITE_AUTH_BASE', '')
    vi.stubEnv('DEV', false)
    vi.resetModules()
    const calls = fakeApi({})
    const { default: Unconfigured } = await import('../src/App.jsx')
    render(<Unconfigured />)
    expect(await screen.findByText(/VITE_AUTH_BASE/)).toBeTruthy()
    expect(screen.queryByLabelText('Mot de passe')).toBe(null)
    expect(calls).toEqual([])
    vi.unstubAllEnvs()
    vi.resetModules()
  })
})
