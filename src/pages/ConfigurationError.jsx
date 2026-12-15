// Shown instead of the sign-in when the build has no address for the auth service (VITE_AUTH_BASE).
export default function ConfigurationError() {
  return (
    <div className="signin">
      <h1>
        Fidelia <em>installateur</em>
      </h1>
      <p role="alert">
        Ce site n’a pas d’adresse pour la connexion (<code>VITE_AUTH_BASE</code>). Reconstruisez-le avec cette variable.
      </p>
    </div>
  )
}
