# Fidelia Admin

The SaaS admin screen for the Fidelia team. React + Vite, no UI framework,
talking only to the Fidelia API (`../fidelia-BE/backend-api`).

| Page | What it does | API |
|---|---|---|
| Commerces | List and search shops, create one (shop, merchant login and payment QR in one go), edit, replace the QR | `/api/admin/venues` |
| Fiche commerce → Photos et vidéos | Upload, reorder and delete a shop's media (10 photos, 3 videos of 60 s) | `/api/admin/venues/{id}/media` |
| Inscriptions | Merchants' own sign-up requests: approve (creates the shop) or refuse | `/api/admin/partner-requests` |
| Ajouter une personne | Enrol a merchant (linked to a shop) or a field agent; the person is created at `auth`, which sends the temporary password on WhatsApp. Suspending or signing out an account is done in `auth` | `/api/admin/users/roles` |
| Erreurs des apps | Errors reported by the apps and the site, grouped by bug | `/api/admin/client-events` |

## Sign-in

Phone number + password at the platform `auth` service (`POST /v1/login`, product `fidelia`), like the apps. The person chooses
**Agent terrain** (`app: "agent"`: enrol shops, see their own) or **Administrateur** (`app: "admin"`: everything, and the code of the
authenticator app is required). A first sign-in with a temporary password goes on to choosing a new one. Role changes ask for the
password and the authenticator code again (`POST /v1/step-up`). The access token stays in memory; the refresh token in
`sessionStorage`, so closing the tab ends the session.

Admins and agents are created at `auth` (a super admin, with the authenticator code), not here. Locally, run `auth` and set
`VITE_AUTH_BASE` (default `http://localhost:8080` in `npm run dev`).

## Commands

```bash
npm install
npm run dev      # http://localhost:5174, API at http://localhost:8000
npm run build
npm run lint
```

Run the backend locally with `CORS_ORIGINS=http://localhost:5174`, and `auth` with the same origin allowed.

## Configuration

| Variable | Meaning |
|---|---|
| `VITE_FIDELIA_API_BASE` | The API's base URL, e.g. `https://api.fidelia.ci`. Default `http://localhost:8000`. |
| `VITE_AUTH_BASE` | The platform auth service's base URL, e.g. `https://auth.example.org`. **Required in a build**: without it the site shows a configuration error. Default `http://localhost:8080` in `npm run dev` only. |

The API's `CORS_ORIGINS` must include this site's origin.

## Deploy

[`render.yaml`](render.yaml) deploys it as a free Render static site. Set
`VITE_FIDELIA_API_BASE` and `VITE_AUTH_BASE`, add the site's URL to the API's `CORS_ORIGINS`, and
tighten the Content-Security-Policy to the API and media origins once known.
The site is `noindex` and cannot be framed.
