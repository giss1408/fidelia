import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import SignIn from '../src/pages/SignIn.jsx'
import { fakeApi, pair } from './server.js'

describe('the sign-in form', () => {
  it('lets the person choose Agent or Admin, and asks for the authenticator code only for an admin', async () => {
    fakeApi({})
    render(<SignIn />)
    expect(screen.getByLabelText('Je suis')).toBeTruthy()
    expect(screen.queryByLabelText(/Code de l’application d’authentification/)).toBe(null)
    await userEvent.selectOptions(screen.getByLabelText('Je suis'), 'admin')
    expect(screen.getByLabelText(/Code de l’application d’authentification/)).toBeTruthy()
  })

  it('an admin without a code is told one is required, and nothing is sent', async () => {
    const calls = fakeApi({})
    render(<SignIn />)
    await userEvent.clear(screen.getByLabelText('Numéro de téléphone'))
    await userEvent.type(screen.getByLabelText('Numéro de téléphone'), '0700000009')
    await userEvent.type(screen.getByLabelText('Mot de passe'), 'pw-1')
    await userEvent.selectOptions(screen.getByLabelText('Je suis'), 'admin')
    await userEvent.click(screen.getByRole('button', { name: 'Se connecter' }))
    expect(await screen.findByText(/code/i, { selector: '[role="alert"], .error, p' })).toBeTruthy()
    expect(calls).toEqual([])
  })

  it('an agent signs in with app agent and no code', async () => {
    const calls = fakeApi({ 'POST /v1/login': () => [200, pair('agent')] })
    render(<SignIn />)
    await userEvent.clear(screen.getByLabelText('Numéro de téléphone'))
    await userEvent.type(screen.getByLabelText('Numéro de téléphone'), '0700000004')
    await userEvent.type(screen.getByLabelText('Mot de passe'), 'pw-1')
    await userEvent.click(screen.getByRole('button', { name: 'Se connecter' }))
    await screen.findByRole('button', { name: 'Se connecter' })
    expect(calls[0].body).toEqual({ phone: '0700000004', password: 'pw-1', product: 'fidelia', app: 'agent' })
    expect(calls.filter((c) => c.path.includes('/otp'))).toEqual([])
  })

  it('a temporary password leads to choosing a new one', async () => {
    const calls = fakeApi({
      'POST /v1/login': () => [200, { ...pair('agent'), must_change_password: true }],
      'POST /v1/password/change': () => [204],
      'POST /v1/refresh': () => [200, pair('agent')],
    })
    render(<SignIn />)
    await userEvent.clear(screen.getByLabelText('Numéro de téléphone'))
    await userEvent.type(screen.getByLabelText('Numéro de téléphone'), '0700000004')
    await userEvent.type(screen.getByLabelText('Mot de passe'), 'temp-pw')
    await userEvent.click(screen.getByRole('button', { name: 'Se connecter' }))
    await userEvent.type(await screen.findByLabelText(/Nouveau mot de passe/), 'a-new-password-1')
    await userEvent.click(screen.getByRole('button', { name: 'Enregistrer' }))
    await waitFor(() => expect(calls.length).toBe(3))
    expect(calls.map((c) => c.path)).toEqual(['/v1/login', '/v1/password/change', '/v1/refresh'])
  })
})
