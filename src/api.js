// The only way this app talks to the Fidelia API and to the platform sign-in service (`auth`).
//
// Sign-in is phone number + password at `auth`, as the apps do it: product "fidelia", app "agent" (a field agent: enrol shops, see their
// own) or "admin" (the team: also the authenticator code). Fidelia only receives the access token `auth` issued. `sessionRole()` says
// which kind of session this is.
// The access token lives in memory only. The refresh token lives in
// sessionStorage, so a reload keeps the session but closing the tab ends it.
// An admin session can approve shops and move accounts: it should not
// outlive the tab on a shared office computer.

export const API_BASE = (import.meta.env.VITE_FIDELIA_API_BASE || import.meta.env.VITE_HOSSOUKO_API_BASE || import.meta.env.VITE_DJASSA_API_BASE || 'http://localhost:8000').replace(/\/+$/, '')

// The auth service's address, no trailing slash. Required in a build (empty = the site shows a configuration error); a local dev server
// and the tests default to a local auth service.
export function resolveAuthBase(env) {
  const configured = (env.VITE_AUTH_BASE || '').trim().replace(/\/+$/, '')
  if (configured) return configured
  return env.DEV ? 'http://localhost:8080' : ''
}
export const AUTH_BASE = resolveAuthBase(import.meta.env)

const REFRESH_KEY = 'fidelia-installer-refresh'
let accessToken = null
let role = null
let renewing = null
const listeners = new Set()

export class ApiError extends Error {
  constructor(status, message) {
    super(message)
    this.status = status
  }
}

function readRefresh() {
  try {
    return sessionStorage.getItem(REFRESH_KEY)
  } catch {
    return null
  }
}

// `auth` names the team's roles super_admin and admin; this site has one admin session.
const sessionRoleOf = (name) => (name === 'super_admin' || name === 'admin' ? 'admin' : name)

function storePair(pair) {
  accessToken = pair.access_token
  role = sessionRoleOf(pair.role)
  try {
    sessionStorage.setItem(REFRESH_KEY, pair.refresh_token)
  } catch {
    // Private mode: the session lasts until reload.
  }
  listeners.forEach((fn) => fn(true))
}

export function clearSession() {
  accessToken = null
  role = null
  try {
    sessionStorage.removeItem(REFRESH_KEY)
  } catch {
    // nothing to clear
  }
  listeners.forEach((fn) => fn(false))
}

// "admin" or "agent". Decides what the screens offer; the server enforces it.
export const sessionRole = () => role

export function onSessionChange(fn) {
  listeners.add(fn)
  return () => listeners.delete(fn)
}

async function decode(response, explain = () => undefined) {
  const text = await response.text()
  let body = null
  try {
    body = text ? JSON.parse(text) : null
  } catch {
    body = null
  }
  if (response.ok) return body
  const detail = body && body.detail
  const message = typeof detail === 'string' ? explain(detail) || detail : Array.isArray(detail) ? detail.map((d) => d.msg).join(' · ') : `Erreur ${response.status}`
  throw new ApiError(response.status, message)
}

// Refresh tokens are single use: concurrent renewals share one request, or
// the server would read the second as a stolen token and end the session.
export function renew() {
  if (!renewing) {
    renewing = (async () => {
      const refresh = readRefresh()
      if (!refresh) return false
      const response = await fetch(`${AUTH_BASE}/v1/refresh`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ refresh_token: refresh }),
      })
      if (response.status === 401) {
        clearSession()
        return false
      }
      storePair(await decode(response))
      return true
    })().finally(() => {
      renewing = null
    })
  }
  return renewing
}

export async function api(path, { method = 'GET', body, form, retry = true } = {}) {
  if (!accessToken && !(await renew())) throw new ApiError(401, 'Session expirée')
  const headers = { Authorization: `Bearer ${accessToken}` }
  let payload
  if (form) payload = form
  else if (body !== undefined) {
    headers['Content-Type'] = 'application/json'
    payload = JSON.stringify(body)
  }
  const response = await fetch(`${API_BASE}${path}`, { method, headers, body: payload })
  if (response.status === 401 && retry && (await renew())) return api(path, { method, body, form, retry: false })
  if (response.status === 401) clearSession()
  return decode(response)
}

// Uploads report progress, which fetch cannot: a 100 MB video over an office
// connection takes a while, and a bar is the difference between waiting and
// clicking again.
export async function upload(path, file, onProgress) {
  if (!accessToken && !(await renew())) throw new ApiError(401, 'Session expirée')
  const send = () =>
    new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest()
      xhr.open('POST', `${API_BASE}${path}`)
      xhr.setRequestHeader('Authorization', `Bearer ${accessToken}`)
      xhr.upload.onprogress = (e) => e.lengthComputable && onProgress?.(e.loaded / e.total)
      xhr.onload = () => resolve(new Response(xhr.responseText, { status: xhr.status }))
      xhr.onerror = () => reject(new ApiError(0, 'Connexion impossible'))
      const form = new FormData()
      form.append('file', file)
      xhr.send(form)
    })
  let response = await send()
  if (response.status === 401 && (await renew())) response = await send()
  return decode(response)
}

async function authPost(path, body, headers = {}) {
  const response = await fetch(`${AUTH_BASE}${path}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...headers },
    body: JSON.stringify(body),
  })
  return decode(response, authMessage)
}

const AUTH_MESSAGES = {
  invalid_credentials: 'Numéro ou mot de passe incorrect.',
  invalid_totp: 'Code de l’application d’authentification incorrect ou déjà utilisé.',
  totp_not_set_up: 'L’application d’authentification n’est pas encore configurée pour ce compte. Voir un super administrateur.',
  not_activated: 'Ce compte n’est pas encore activé.',
  account_blocked: 'Ce compte est suspendu. Contactez Fidelia.',
  no_access_to_app: 'Ce numéro n’a pas accès à cet espace (accès réservé à l’équipe Fidelia et aux agents).',
  login_locked: 'Trop d’essais. Réessayez dans 15 minutes.',
  temp_password_expired: 'Ce mot de passe temporaire a expiré. Demandez-en un nouveau à l’équipe.',
  rate_limited: 'Trop de tentatives. Réessayez dans quelques minutes.',
  weak_password: 'Mot de passe trop simple : choisissez-en un autre.',
}
const authMessage = (detail) => AUTH_MESSAGES[detail]

const CODE_REQUIRED = 'Le code de l’application d’authentification (6 chiffres) est obligatoire pour un administrateur.'

// The temporary password just typed, in memory only: the forced "choose a new password" step sends it as the current one.
let pending = null

// Signs in at auth. An admin must give the authenticator code: without one nothing is sent. Answers { mustChangePassword: true } (and
// opens no session) when the password is a temporary one; the new password is chosen with changePassword().
export async function signIn({ phone, password, app, totp }) {
  if (app === 'admin' && !/^\d{6}$/.test(totp || '')) throw new ApiError(422, CODE_REQUIRED)
  const body = { phone, password, product: 'fidelia', app }
  if (app === 'admin') body.totp = totp
  const answer = await authPost('/v1/login', body)
  if (answer.must_change_password) {
    pending = { access: answer.access_token, refresh: answer.refresh_token, password }
    return { mustChangePassword: true }
  }
  pending = null
  storePair(answer)
  return { mustChangePassword: false }
}

// Replaces the temporary password, then renews the session, which issues a token without the "must change" mark.
export async function changePassword(newPassword) {
  if (!pending) throw new ApiError(401, 'Session expirée')
  await authPost('/v1/password/change', { current_password: pending.password, new_password: newPassword }, { Authorization: `Bearer ${pending.access}` })
  try {
    sessionStorage.setItem(REFRESH_KEY, pending.refresh)
  } catch {
    // Private mode: nothing to renew from.
  }
  pending = null
  if (!(await renew())) throw new ApiError(401, 'Session expirée')
}

// Re-proves the password (and the authenticator code, for an admin) just before a sensitive action, and keeps the fresh access token.
export async function stepUp(password, totp) {
  if (!accessToken) throw new ApiError(401, 'Session expirée')
  const body = { password }
  if (totp) body.totp = totp
  const answer = await authPost('/v1/step-up', body, { Authorization: `Bearer ${accessToken}` })
  accessToken = answer.access_token
}

export async function signOut() {
  const refresh = readRefresh()
  if (refresh) await authPost('/v1/logout', { refresh_token: refresh }).catch(() => {})
  clearSession()
}
