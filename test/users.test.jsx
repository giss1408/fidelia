import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import Users from '../src/pages/Users.jsx'
import { fakeApi, signInAs } from './server.js'

describe('adding a person', () => {
  it('enrols a field agent: the number and the role, nothing else', async () => {
    await signInAs('admin')
    const calls = fakeApi({ 'POST /api/admin/users/roles': () => [200, { phone_masked: '07 •• •• 88 88', roles: ['agent'], venue_id: null }] })
    render(<Users />)
    await userEvent.type(screen.getByLabelText('Numéro de téléphone'), '0788888888')
    await userEvent.selectOptions(screen.getByLabelText('Rôle'), 'agent')
    await userEvent.click(screen.getByRole('button', { name: 'Ajouter' }))
    expect(calls.find((c) => c.path === '/api/admin/users/roles').body).toEqual({ phone: '0788888888', role: 'agent' })
    expect(await screen.findByText(/07 •• •• 88 88/)).toBeTruthy()
  })

  it('enrols a merchant on a shop', async () => {
    await signInAs('admin')
    const calls = fakeApi({ 'POST /api/admin/users/roles': () => [200, { phone_masked: '07 •• •• 88 88', roles: ['merchant'], venue_id: 12 }] })
    render(<Users />)
    await userEvent.type(screen.getByLabelText('Numéro de téléphone'), '0788888888')
    await userEvent.selectOptions(screen.getByLabelText('Rôle'), 'merchant')
    await userEvent.type(screen.getByLabelText(/commerce n°/), '12')
    await userEvent.click(screen.getByRole('button', { name: 'Ajouter' }))
    expect(calls.find((c) => c.path === '/api/admin/users/roles').body).toEqual({ phone: '0788888888', role: 'merchant', venue_id: 12 })
  })

  it('has no lookup, suspend or sign-out-everywhere: those are done in auth', async () => {
    await signInAs('admin')
    fakeApi({})
    render(<Users />)
    for (const name of ['Chercher', 'Suspendre', 'Déconnecter partout', 'Réactiver']) expect(screen.queryByRole('button', { name })).toBe(null)
  })

  it('asks for the password and the authenticator code when the server wants a fresh proof, then retries', async () => {
    await signInAs('admin')
    let attempts = 0
    const calls = fakeApi({
      'POST /api/admin/users/roles': () => (++attempts === 1 ? [403, { detail: 'step_up_required' }] : [200, { phone_masked: '07 •• •• 88 88', roles: ['agent'], venue_id: null }]),
      'POST /v1/step-up': () => [200, { access_token: 'access-fresh' }],
    })
    render(<Users />)
    await userEvent.type(screen.getByLabelText('Numéro de téléphone'), '0788888888')
    await userEvent.selectOptions(screen.getByLabelText('Rôle'), 'agent')
    await userEvent.click(screen.getByRole('button', { name: 'Ajouter' }))
    await userEvent.type(await screen.findByLabelText('Mot de passe'), 'pw-1')
    await userEvent.type(screen.getByLabelText(/Code de l’application d’authentification/), '654321')
    await userEvent.click(screen.getByRole('button', { name: 'Confirmer' }))
    expect(await screen.findByText(/07 •• •• 88 88/)).toBeTruthy()
    expect(calls.find((c) => c.path === '/v1/step-up').body).toEqual({ password: 'pw-1', totp: '654321' })
    expect(attempts).toBe(2)
  })
})

describe('the shops list', () => {
  it('says who enrolled each shop', async () => {
    await signInAs('admin')
    fakeApi({
      'GET /api/admin/venues': () => [200, [
        { id: 9, name: 'Superette Agent', category: 'superette', commune: 'Cocody', accepts_payment: false, payout_provider: null,
          has_merchant: true, images: 0, videos: 0, is_sample: false, enrolled_by: '+2250700000004' },
      ]],
    })
    const { default: Shops } = await import('../src/pages/Shops.jsx')
    render(<Shops />)
    expect(await screen.findByText('+2250700000004')).toBeTruthy()
    expect(screen.getByRole('columnheader', { name: 'Inscrit par' })).toBeTruthy()
  })
})
