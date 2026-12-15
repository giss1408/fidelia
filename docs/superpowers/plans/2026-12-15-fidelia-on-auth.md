# Fidelia on the platform sign-in service: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Fidelia's server, customer app, retailer app and installer web app sign in, sign up and enrol people only through `auth`; SMS login, Fidelia's own tokens and its `users` table are gone.

**Architecture:** `auth` already issues the tokens Fidelia accepts (`core/sso.py`). Fidelia stops issuing tokens, asks `auth` to create the people it enrols (`/v1/service/staff`), and keeps business data keyed by `tel:+...`. Work in five repositories, one branch each; no data migration (no production).

**Tech Stack:** FastAPI + SQLAlchemy + Alembic + pytest (`djassa-BE/backend-api`), Flutter (`djassa-App-user`, `djassa-App-retailer`), React + vitest (`djassa-installer`), `regisse-platform/auth` config.

**Spec:** `djassa-BE/docs/superpowers/specs/2026-12-15-fidelia-on-auth-design.md` (with "Added in planning" at its end).

## Global Constraints
- "Nothing is merged, pushed or deployed without the owner's yes." Commit locally only. `regisse-platform` is public on GitHub.
- "No SMS code anywhere: no Orange or Africa's Talking, no codes, no cost lines." "No data migration: there is no production."
- Never print, log or commit a password, token, code, service key or authenticator key. Never read `test_accounts/admin.json`.
- Branch `platform/fidelia-on-auth` in `djassa-BE`, `djassa-App-user`, `djassa-App-retailer`, `djassa-installer`; `fidelia-staff-roles` in `regisse-platform`. Never commit on `main`.
- Commit messages end with `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`.
- Server tests: `cd djassa-BE/backend-api && pytest -q`. Apps: `flutter test && flutter analyze`. Installer: `npm test && npm run lint`. Auth: a wrapper that reads the pytest summary (`make -C auth test` always exits 0).
- Roles and apps in `auth` for `fidelia`: customer app→`customer`; merchant app→`merchant`,`cashier`; `agent` app→`agent`; `admin` app→`super_admin`,`admin` (authenticator code). Fidelia's role names after `ROLE_MAP`: customer, merchant, cashier, agent, admin.

## Review Focus
1. `auth` refuses or is down while enrolling a shop owner, cashier or agent: nothing half-made (no shop link, no staff row), a clear error.
2. A customer with a valid token and no row in Fidelia can use every customer route, including deleting the account and recording consent.
3. SSO misconfigured or off: every protected route fails closed (401/503), never open; a token for another audience, without a Fidelia role, or with the temporary-password mark is refused.
4. A number change coming from `auth` moves every phone-keyed table once, is idempotent, and the number-change history survives the migration of a database that already holds rows.
5. A removed cashier loses access at once (`auth` role removed and the shop link checked on every request).

---

### Task 1: `auth` lets Fidelia enrol its own staff
**Repo:** `regisse-platform`, branch `fidelia-staff-roles`.
**Files:** Modify `auth/app/config.py`; Test `auth/tests/test_fidelia_staff.py`; Modify `auth/docs/ROLES.md` (one line).
**Interfaces:** Produces: product `fidelia` has `service_staff_roles = ["merchant", "cashier", "agent"]` (never `admin`/`super_admin`).
- [ ] Step 1: Write `test_fidelia_staff.py` (copy the service-key setup of the supermarket's staff test): fidelia key enrols `merchant`, `cashier`, `agent` → 201, `existing: false`, `activation: "relay"`; role `admin` → 403 `role_not_allowed`; an active fidelia customer enrolled as `merchant` → 201 `existing: true` and keeps her password; another product's key cannot remove a fidelia staff member.
- [ ] Step 2: Run it. Expected: FAIL (`role_not_allowed` for merchant).
- [ ] Step 3: Add `"service_staff_roles": ["merchant", "cashier", "agent"]` to the `fidelia` entry of `DEFAULT_PRODUCTS`.
- [ ] Step 4: Run the new file, then the whole auth suite with the wrapper. Expected: all pass (184 + new).
- [ ] Step 5: Check, read-only over SSH, that staging does not override the products with an environment variable (names only, never values). If it does, note it in the ledger: the owner must change it at deploy.
- [ ] Step 6: Commit.

### Task 2: Fidelia's client for `auth`, and test sign-in helpers
**Repo:** `djassa-BE`. **Files:** Create `backend-api/app/core/auth_client.py`, `backend-api/tests/platform_auth.py`, `backend-api/tests/test_auth_client.py`; Modify `backend-api/tests/conftest.py`.
**Interfaces:** Produces (`app/core/auth_client.py`):
```python
class AuthRefused(Exception):  code: str          # the `detail` of a 4xx from auth
class AuthUnavailable(Exception): ...             # not configured, network error, 5xx
async def enrol_staff(phone_e164: str, display_name: str, role: Literal["merchant", "cashier", "agent"]) -> str   # auth user id
async def remove_staff(auth_user_id: str) -> None
_transport: httpx.AsyncBaseTransport | None = None   # tests set it
```
URL and key come from `FIDELIA_SSO_AUTH_URL` and `FIDELIA_SSO_SERVICE_KEY`; `enrol_staff` posts `{"phone","display_name","role","allow_existing": true}` to `/v1/service/staff` with header `X-Service-Key`. Produces (`tests/platform_auth.py`): `headers(role: str = "customer", phone: str | None = None) -> dict` (a bearer for a locally signed `auth` token; default phones are the seed's `DEV_*` numbers), `FakeAuth` (records `enrolled: list[tuple[phone, name, role]]` and `removed: list[str]`, can be told `refuse(code)` or `down()`), and an autouse fixture `platform` in `conftest.py` that turns SSO on with a throwaway Ed25519 key (the `test_sso.py` approach) and installs a `FakeAuth` as `auth_client._transport`.
- [ ] Step 1: Record the baseline: run the whole suite and write its passing count in the ledger.
- [ ] Step 2: `test_auth_client.py`: 201 returns the id; 409 `phone_taken` raises `AuthRefused("phone_taken")`; 500 and a connect error raise `AuthUnavailable`; an unset URL raises `AuthUnavailable`; `remove_staff` sends DELETE once. Run: Expected FAIL (module missing).
- [ ] Step 3: Implement `auth_client.py` and `platform_auth.py`; the `platform` fixture must not break `test_sso.py` (it keeps its own client fixture).
- [ ] Step 4: Run the whole suite. Expected: the baseline count, all passing. Commit.

### Task 3: The suite stops using the demo and SMS sign-ins
**Files:** every `tests/*.py` that calls `/api/token` (34 files) or `/api/auth/otp/*` (7 files).
**Interfaces:** Consumes `platform_auth.headers`.
- [ ] Step 1: In each file replace its local sign-in helper by `headers(role, phone)`: `demo`→`headers("merchant")`, `client`→`headers("customer")`, `admin`→`headers("admin")`, `otp/verify` helpers→`headers(app_role, phone)`. No assertion changes. Tests of the legacy endpoints themselves (`test_auth_otp`, `test_otp_sender`, `test_orange_delivery`, the recovery and sign-in parts of `test_account_recovery` and `test_admin_api`) are left for Task 6.
- [ ] Step 2: Run each file as converted, then the whole suite. Expected: the baseline count, all passing, and no call to `/api/token` outside the legacy-endpoint tests (`grep -c "api/token" tests/*.py`).
- [ ] Step 3: Commit.

### Task 4: People are created in `auth`; consent route
**Files:** Modify `app/api/staff.py`, `app/api/onboarding.py`, `app/api/auth.py` (grant), `app/models.py` (`VenueStaff.auth_user_id`), `app/api/customer.py` (consent); Create `alembic/versions/0031_venue_staff_auth_user.py`; Test `tests/test_enrol_in_auth.py`, `tests/test_loyalty_consent_route.py`.
**Interfaces:** Consumes `auth_client`. Produces: `VenueStaff.auth_user_id: str | None`; `POST /api/customer/loyalty-consent` body `{"version": str}` → 204, role `customer`, calls `loyalty_consent.grant(db, phone_key, source=loyalty_consent.APP, version=..., now=...)`; `POST /api/admin/users/roles` accepts `role` in `("merchant", "agent")` only (`admin` answers 422 `granted_in_auth`).
- [ ] Step 1: `test_enrol_in_auth.py`: (a) adding a cashier calls `enrol_staff(phone, name, "cashier")` once and stores `auth_user_id`; (b) `AuthRefused("phone_taken")` → 409 with a French message and no `VenueStaff` row; (c) `AuthUnavailable` → 503 `auth_unavailable`, no row; (d) removing a cashier calls `remove_staff(auth_user_id)` once; (e) enrolling a shop with `merchant_phone` (agent, admin, and partner-request approval) calls `enrol_staff(..., "merchant")` before the commit and, on refusal or outage, creates no venue; (f) granting `agent` calls `enrol_staff(..., "agent")`; granting `admin` → 422; (g) no courtesy SMS is sent (`_notify` is deleted).
- [ ] Step 2: `test_loyalty_consent_route.py`: a token with no Fidelia row records consent and a second call is idempotent; a merchant token is refused.
- [ ] Step 3: Run both: Expected FAIL. Implement. Enrol after validation and before commit; if the commit then fails, call `remove_staff` best-effort. Drop the `last_login_at` field from `StaffOut`. The migration adds the nullable column only.
- [ ] Step 4: Whole suite green. Commit.

### Task 5: Account deletion and number moves no longer need the user table
**Files:** Modify `app/services/account_delete.py`, `app/services/account_move.py`, `app/api/account.py`, `app/models.py` (`AccountNumberChange`); Create `alembic/versions/0032_number_changes_by_phone.py`; Test `tests/test_account_delete.py` (adapt), `tests/test_phone_keys.py` (the OWNED/AUDIT column-coverage test moved out of `test_account_recovery.py`), `tests/test_number_change_migration.py`.
**Interfaces:** Produces: `delete_account(db, phone_e164: str, roles: frozenset[str], now, *, staff=False, decided_by=None)` (no `models.User`); `move_phone_keys(db, old, new)` unchanged; `AccountNumberChange` keyed by `old_phone_e164`/`new_phone_e164` only (`user_id` dropped, rows kept).
- [ ] Step 1: Adapt the delete tests: a customer token with no row deletes her data (`DELETE /api/account`), a merchant token is refused 409, an admin decision on a deletion request still anonymizes; `/internal/phone-changed` moves keys once, a second call answers `moved: false`, a wrong key is 403. `test_number_change_migration.py`: upgrade from 0031 with a `users` row and two `account_number_changes` rows keeps both rows and their phones.
- [ ] Step 2: Run: Expected FAIL. Implement: remove the `models.User` lookups (roles come from the token), the session revocation and the "number taken" check against `users`; the hook records an `AccountNumberChange(method="auth")`. The migration drops `user_id` (use `batch_alter_table` for SQLite).
- [ ] Step 3: Whole suite green. Commit.

### Task 6: Remove the legacy sign-in and SMS
**Files:** Delete `app/core/otp.py`, `app/services/otp_sender.py`, `app/api/orange_sms.py`, the tests `test_auth_otp.py`, `test_otp_sender.py`, `test_orange_delivery.py` and the recovery and sign-in parts of `test_account_recovery.py` and `test_admin_api.py`; Modify `app/api/auth.py` (keep `grant_role`, `/auth/me` and helpers `phone_or_422`, `utcnow`), `app/api/account.py` (keep deletion and the hook), `app/api/onboarding.py` (partner request without a phone code), `app/core/security.py`, `app/core/sso.py`, `app/main.py`, `app/metrics.py`, `app/core/countries.py`, `app/seed.py`, `app/services/purge.py`, `app/models.py`; Create `alembic/versions/0033_drop_legacy_sign_in.py`; Test `tests/test_fail_closed.py`, `tests/test_no_sms.py`.
**Interfaces:** Produces: `security.get_current_user` accepts only `auth` tokens; `create_access_token`, `decode_access_token`, `pwd_context`, the `/token` demo route and `FIDELIA_SECRET_KEY` disappear; startup refuses to run unless `sso.enabled()` when `FIDELIA_ENV != "test"`; tables `otp_challenges`, `refresh_tokens`, `recovery_requests`, `users` are dropped; `PartnerRequestIn` has no `code`; `/partner-requests/code`, `/auth/*` (except `/auth/me`), `/admin/recovery-requests*`, `/admin/users` (lookup, disable, roles/revoke) and `/admin/users/revoke-sessions` are gone (done in `auth`).
- [ ] Step 1: `test_fail_closed.py`: SSO disabled → a protected route answers 401 and the startup check raises; a token for audience `flariane`, a token with role `viewer`, a token with `mcp`, an expired token → 401. `test_no_sms.py`: `app.openapi()` has no path containing `otp`, `recovery` or `orange`; importing `app.main` does not import `otp_sender`.
- [ ] Step 2: Run: Expected FAIL. Implement the removals; the seed no longer creates `User` rows (roles come from tokens); `purge_expired` keeps client and usage events only.
- [ ] Step 3: Migration `0033` drops the four tables. Run `alembic upgrade head` on SQLite from an empty database and from a 0032 database holding rows. Expected: success.
- [ ] Step 4: Whole suite green. `grep -rniE "otp|orange|africastalking|sms" app tests` shows only intentional text. Commit.

### Task 7: Configuration, documentation and the leftovers gate
**Files:** Modify `backend-api/platform.env.defaults`, `render.yaml`, `render.production.yaml`, `k8s/`, `charts/`, `terraform/`, `vault/` (SMS secrets and variables), `README.md`, `CHANGELOG.md`, `backend-api/README.md`, `CONTRIBUTING.md`; Create `scripts/check-no-sms.sh`.
- [ ] Step 1: `scripts/check-no-sms.sh` greps tracked files (excluding `docs/superpowers` and `CHANGELOG.md`) for `ORANGE_|AT_API_KEY|AFRICASTALKING|OTP_|TEST_OTP_NUMBERS|FIDELIA_SECRET_KEY` and exits 1 on any hit. Run it: Expected FAIL with a list.
- [ ] Step 2: Remove or rewrite each hit; `FIDELIA_SSO_*` is documented as required; add a CHANGELOG entry. Run the script: Expected exit 0. Whole suite green. Commit.

### Task 8: Customer app
**Repo:** `djassa-App-user`, branch `platform/fidelia-on-auth`. **Files:** Modify `lib/core/auth/auth_repository.dart`, `lib/core/config/env.dart`, `lib/core/providers.dart`, `lib/features/account_screen.dart`, the sign-up screen, `README.md`; Test `test/auth_service_test.dart` and the tests of removed screens.
**Interfaces:** Consumes `POST /api/customer/loyalty-consent`. Produces: `Env.authBase` required (the app shows a configuration error at start if empty); `AuthRepository` has one path.
- [ ] Step 1: Tests first: after activation succeeds the app posts the consent version once to `/api/customer/loyalty-consent`; with `FIDELIA_AUTH_BASE` unset the app shows a configuration error, not a sign-in screen; no screen or repository method mentions `verifyNumber`, `correctNumber`, `numberRefused`, `fileRecovery` or `revokeOtherSessions`.
- [ ] Step 2: Run: Expected FAIL. Delete the legacy branches, screens and `_unavailableInAuth`; keep the platform flows; wording as in the Scolaris app.
- [ ] Step 3: `flutter test && flutter analyze` green. Commit.

### Task 9: Retailer app
**Repo:** `djassa-App-retailer`, same branch name. Same shape as Task 8.
- [ ] Step 1: Tests first: sign-in uses `/v1/login` with `app: "merchant"`; the cashier list no longer shows an "invited" label (the server field is gone); no legacy path remains; `FIDELIA_AUTH_BASE` required.
- [ ] Step 2: Implement (delete the legacy branches; in `lib/features/demo/demo_backend.dart` remove any SMS-code emulation). `flutter test && flutter analyze` green. Commit.

### Task 10: Installer web app (agents and admins)
**Repo:** `djassa-installer`, same branch name. **Files:** Modify `src/api.js`, `src/pages/SignIn.jsx`, `src/App.jsx`, `src/pages/Users.jsx`; Delete `src/pages/Recovery.jsx` and its route; update `test/*.js`, `README.md`, `vite.config.js` env docs.
**Interfaces:** Produces: sign-in with phone, password and, for admins only, an authenticator code, against `VITE_AUTH_BASE`: `POST /v1/login {phone, password, product: "fidelia", app: "agent"|"admin", totp}`, renewal `POST /v1/refresh`, `POST /v1/logout`; the form lets the person choose "Agent" or "Admin". `Users.jsx` becomes "Add a person": phone, role `merchant` (with a shop) or `agent`, calling `POST /api/admin/users/roles`; the lookup, disable and revoke buttons are removed (they are done in `auth`).
- [ ] Step 1: Tests first (vitest): the sign-in posts to the auth base with the right `app`; an admin without a code is told one is required; a 401 from refresh signs out; no request goes to `/api/auth/otp/*`.
- [ ] Step 2: Run: Expected FAIL. Implement. `npm test && npm run lint` green. Commit.

### Task 11: Owner-run: staging deploy and live test (not run by the executor)
- [ ] Approve and merge; deploy `auth` (Task 1), then `fidelia` (`scripts/deploy.sh`); rebuild the apps and the installer with the staging auth base; create a Fidelia `admin` account in `auth` with a super admin; then: register a customer from the app, activate it from the team inbox, sign in, earn and spend a point, enrol a shop as an agent, add a cashier, change a number, delete the account. Expected: each step works and no SMS provider is contacted.
