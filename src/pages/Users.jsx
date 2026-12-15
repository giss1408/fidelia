import { useState } from 'react'
import { ApiError, api, stepUp } from '../api.js'
import { useAction } from '../lib.js'
import { ErrorBox, Field } from '../ui.jsx'

// Gives a number the right to use Fidelia Pro (a shop's owner) or this site (a field agent). The person is created at `auth`, which sends
// the temporary password on WhatsApp. Suspending, signing out everywhere and removing access are done in `auth`.
export default function Users() {
  const [phone, setPhone] = useState('')
  const [role, setRole] = useState('merchant')
  const [venueId, setVenueId] = useState('')
  const [done, setDone] = useState(null)
  const [proof, setProof] = useState(null) // { password, totp } while the server wants a fresh proof
  const action = useAction()

  const body = () => ({ phone, role, ...(role === 'merchant' && venueId ? { venue_id: Number(venueId) } : {}) })

  const send = async () => {
    const result = await api('/api/admin/users/roles', { method: 'POST', body: body() })
    setDone(result)
    setProof(null)
  }

  const add = (e) => {
    e.preventDefault()
    setDone(null)
    action.run(async () => {
      try {
        await send()
      } catch (error) {
        // A role change needs a fresh proof of who is asking: the password and the authenticator code, once, then the same request again.
        if (error instanceof ApiError && error.status === 403 && error.message === 'step_up_required') {
          setProof({ password: '', totp: '' })
          return
        }
        throw error
      }
    })
  }

  const confirm = (e) => {
    e.preventDefault()
    action.run(async () => {
      await stepUp(proof.password, proof.totp)
      await send()
    })
  }

  return (
    <section>
      <h1>Ajouter une personne</h1>
      <p className="muted">
        Un commerçant (lié à un commerce) ou un agent terrain. Elle reçoit un mot de passe temporaire sur WhatsApp. Pour suspendre un compte, le déconnecter ou lui retirer
        un accès, utilisez l’espace de gestion des comptes (auth).
      </p>
      <form className="card" onSubmit={add}>
        <Field label="Numéro de téléphone">
          <input value={phone} onChange={(e) => setPhone(e.target.value)} inputMode="tel" placeholder="Numéro, ex. 07 12 34 56 78" />
        </Field>
        <Field label="Rôle">
          <select value={role} onChange={(e) => setRole(e.target.value)}>
            <option value="merchant">Commerçant</option>
            <option value="agent">Agent terrain</option>
          </select>
        </Field>
        {role === 'merchant' && (
          <Field label="Lier au commerce n°" hint="Voir l’identifiant dans l’adresse de la fiche commerce.">
            <input value={venueId} onChange={(e) => setVenueId(e.target.value.replace(/\D/g, ''))} inputMode="numeric" />
          </Field>
        )}
        <button disabled={action.busy || phone.length < 8 || proof !== null}>Ajouter</button>
      </form>
      {proof && (
        <form className="card" onSubmit={confirm}>
          <p>Pour confirmer, saisissez à nouveau votre mot de passe et le code de l’application d’authentification.</p>
          <Field label="Mot de passe">
            <input type="password" value={proof.password} onChange={(e) => setProof({ ...proof, password: e.target.value })} autoComplete="current-password" autoFocus />
          </Field>
          <Field label="Code de l’application d’authentification">
            <input value={proof.totp} onChange={(e) => setProof({ ...proof, totp: e.target.value.replace(/\D/g, '').slice(0, 6) })} inputMode="numeric" autoComplete="one-time-code" />
          </Field>
          <button disabled={action.busy || !proof.password || proof.totp.length !== 6}>Confirmer</button>
        </form>
      )}
      <ErrorBox error={action.error} />
      {done && (
        <p className="card">
          {done.phone_masked} : {done.roles.join(', ')}
          {done.venue_id ? ` (commerce n°${done.venue_id})` : ''}. Un mot de passe temporaire lui est envoyé sur WhatsApp.
        </p>
      )}
    </section>
  )
}
