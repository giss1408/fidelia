import { useEffect, useState } from 'react'
import { AUTH_BASE, onSessionChange, renew, sessionRole, signOut } from './api.js'
import ConfigurationError from './pages/ConfigurationError.jsx'
import SignIn from './pages/SignIn.jsx'
import Shops from './pages/Shops.jsx'
import ShopDetail from './pages/ShopDetail.jsx'
import PartnerRequests from './pages/PartnerRequests.jsx'
import Deletions from './pages/Deletions.jsx'
import Users from './pages/Users.jsx'
import AppErrors from './pages/AppErrors.jsx'
import { AgentEnrol, AgentShops } from './pages/Agent.jsx'

// Hash routes: a static site needs no server rewrite rules for them.
const NAV = [
  ['#/shops', 'Commerces'],
  ['#/partners', 'Inscriptions'],
  ['#/deletions', 'Suppressions'],
  ['#/users', 'Utilisateurs'],
  ['#/errors', 'Erreurs des apps'],
]

// A field agent enrols shops on site and sees their own; nothing else.
const AGENT_NAV = [
  ['#/enrol', 'Inscrire un commerce'],
  ['#/mine', 'Mes commerces'],
]

function useHash() {
  const [hash, setHash] = useState(window.location.hash || '')
  useEffect(() => {
    const on = () => setHash(window.location.hash || '')
    window.addEventListener('hashchange', on)
    return () => window.removeEventListener('hashchange', on)
  }, [])
  return hash
}

function AgentPage({ hash }) {
  if (hash.startsWith('#/mine')) return <AgentShops />
  return <AgentEnrol />
}

function Page({ hash }) {
  const shop = hash.match(/^#\/shops\/(\d+)/)
  if (shop) return <ShopDetail id={Number(shop[1])} />
  if (hash.startsWith('#/partners')) return <PartnerRequests />
  if (hash.startsWith('#/deletions')) return <Deletions />
  if (hash.startsWith('#/users')) return <Users />
  if (hash.startsWith('#/errors')) return <AppErrors />
  return <Shops />
}

export default function App() {
  const [session, setSession] = useState(AUTH_BASE ? 'checking' : 'out')
  const hash = useHash()

  useEffect(() => {
    if (!AUTH_BASE) return undefined
    const off = onSessionChange((signedIn) => setSession(signedIn ? 'in' : 'out'))
    renew()
      .then((ok) => setSession(ok ? 'in' : 'out'))
      .catch(() => setSession('out'))
    return off
  }, [])

  // A build without the auth service's address cannot sign anyone in: say so rather than show a form that never works.
  if (!AUTH_BASE) return <ConfigurationError />
  if (session === 'checking') return <p className="center muted">Chargement…</p>
  if (session === 'out') return <SignIn />

  const agent = sessionRole() === 'agent'
  const nav = agent ? AGENT_NAV : NAV
  const current = hash || nav[0][0]
  return (
    <div className="shell">
      <header className="top">
        <a className="brand" href={nav[0][0]}>
          Fidelia <em>installateur</em>
        </a>
        <nav>
          {nav.map(([href, label]) => (
            <a key={href} href={href} className={current.startsWith(href) ? 'active' : ''}>
              {label}
            </a>
          ))}
        </nav>
        <button className="ghost" onClick={signOut}>
          Se déconnecter
        </button>
      </header>
      <main>{agent ? <AgentPage hash={hash} /> : <Page hash={hash} />}</main>
    </div>
  )
}
