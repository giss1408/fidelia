import { useState } from 'react'
import { changePassword, signIn } from '../api.js'
import { useAction } from '../lib.js'
import { ErrorBox, Field } from '../ui.jsx'

// Phone number and password, like the apps; an admin also gives the code of the authenticator app. A first sign-in with a temporary
// password goes on to choosing a new one.
export default function SignIn() {
  const [phone, setPhone] = useState(import.meta.env.DEV ? '0700000009' : '')
  const [password, setPassword] = useState('')
  const [app, setApp] = useState('agent')
  const [totp, setTotp] = useState('')
  const [choosing, setChoosing] = useState(false)
  const [fresh, setFresh] = useState('')
  const action = useAction()

  const submit = (e) => {
    e.preventDefault()
    action.run(async () => {
      const result = await signIn({ phone, password, app, totp })
      if (result.mustChangePassword) setChoosing(true)
    })
  }

  const choose = (e) => {
    e.preventDefault()
    action.run(() => changePassword(fresh))
  }

  return (
    <div className="signin">
      <h1>
        Fidelia <em>installateur</em>
      </h1>
      <p className="muted">Réservé à l’équipe Fidelia et aux agents terrain. Connexion par numéro de téléphone et mot de passe.</p>
      {!choosing ? (
        <form onSubmit={submit}>
          <Field label="Je suis">
            <select value={app} onChange={(e) => setApp(e.target.value)}>
              <option value="agent">Agent terrain</option>
              <option value="admin">Administrateur</option>
            </select>
          </Field>
          <Field label="Numéro de téléphone">
            <input value={phone} onChange={(e) => setPhone(e.target.value)} inputMode="tel" autoFocus placeholder="07 12 34 56 78" />
          </Field>
          <Field label="Mot de passe">
            <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" />
          </Field>
          {app === 'admin' && (
            <Field label="Code de l’application d’authentification" hint="Les 6 chiffres affichés par l’application.">
              <input value={totp} onChange={(e) => setTotp(e.target.value.replace(/\D/g, '').slice(0, 6))} inputMode="numeric" autoComplete="one-time-code" />
            </Field>
          )}
          <button disabled={action.busy || phone.length < 8 || !password}>Se connecter</button>
        </form>
      ) : (
        <form onSubmit={choose}>
          <p>Choisissez un nouveau mot de passe pour continuer.</p>
          <Field label="Nouveau mot de passe" hint="8 caractères au moins.">
            <input type="password" value={fresh} onChange={(e) => setFresh(e.target.value)} autoComplete="new-password" autoFocus />
          </Field>
          <button disabled={action.busy || fresh.length < 8}>Enregistrer</button>
        </form>
      )}
      <ErrorBox error={action.error} />
    </div>
  )
}
