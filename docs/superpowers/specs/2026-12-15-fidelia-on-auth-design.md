# Fidelia on the platform sign-in service: design (2026-12-15)

Status: draft for the owner's approval.

## Intent
Fidelia has its own sign-in: a code sent by SMS on every login, its own tokens, its own user table. The other three products (Scolaris,
eventAfrik, supermarket) use the platform sign-in service `auth`: phone and password, a first code relayed by the team on WhatsApp,
one account system, one team inbox. Fidelia moves to `auth` completely, so a person has one account and one set of rules everywhere.

The owner's decision (2026-12-15): there is no production, so migrate fully, remove SMS, and make Fidelia behave like the others.
Earlier decision (2026-11-19, `regisse-platform/next_steps.md`): Fidelia follows the phone-and-password model with the WhatsApp relay.

## Goals
- Customers, merchants, cashiers, agents and admins sign up, activate, sign in, reset a password, change a number and delete their
  account through `auth`, with the same screens and messages as the other apps.
- Fidelia keeps only its business data (shops, loyalty, wallet, tontine, deals...), keyed by the phone key `tel:+...` as today. Who a
  person is, and which role they hold on `fidelia`, is answered by `auth` alone.
- No SMS code anywhere: no Orange or Africa's Talking, no codes, no cost lines.

## Not goals
- No change to money, loyalty, tontine or deal logic.
- No data migration: there is no production. Staging holds test data only; it is rebuilt, not imported. (`import-fidelia` in `auth`
  stays unused.)
- No iPhone work. The Fidelia admin web app follows separately.

## Approaches
| Approach | Trade-off | Result |
|---|---|---|
| One cut-over: Fidelia server and both apps move to `auth` and delete the old path | Least code, one source of truth; no rollback except git | **Chosen** |
| Keep both sign-ins for a while behind a switch | Rollback nobody needs; two paths to test | Rejected |
| Keep Fidelia's user table, synced from `auth` | Smaller change; two places say who a person is | Rejected |

## Design

### Server (`djassa-BE/backend-api`)
- **Identity and roles come from the `auth` token** (already accepted when `FIDELIA_SSO_ENABLED=1`; that becomes the only way). The
  `ROLE_MAP` in `core/sso.py` stays. A token without a Fidelia role is refused.
- **Remove:** `/token`, `/auth/otp/request`, `/auth/otp/verify`, `/auth/refresh`, `/auth/logout`, the recovery routes
  (`/auth/recovery*`, `/admin/recovery-requests*`), change-number and verify-number routes, `core/otp.py`, `services/otp_sender.py`,
  `api/orange_sms.py`, `OtpChallenge`, `RefreshToken`, the SMS settings and their metrics, and the tests that cover them.
- **People are created in `auth`, by the product, with the service key** (`POST /v1/service/staff`, as Scolaris and the supermarket do):
  a merchant enrolled by an agent (`/admin/venues`, partner-request approval), a cashier added by a shop owner (`/merchant/staff`),
  an agent or admin granted by an admin. If `auth` refuses or is down, the shop or staff entry is not created (no half-made records).
  Removing staff calls `DELETE /v1/service/staff/{id}`.
- **Routes that disable an account, revoke roles or sessions, or move a number** (`/admin/users/*`, `/auth/change-number/*`) go to `auth`'s
  own admin and `/me/phone/*` routes. Fidelia keeps `/internal/phone-changed`, which `auth` calls so that points follow the new number.
- **The `users` table is dropped.** Only two tables point at it: `refresh_tokens` (dropped) and `account_number_changes`, which keeps its
  history but is keyed by phone instead of `user_id` (a migration copies the old numbers, then drops the column). The builder checks
  every other use of `models.User` (`seed`, `purge`, `account_delete`, `account_move`, `staff`, `onboarding`) and replaces it with the
  token's phone key or a call to `auth`.
- **Loyalty consent** was recorded when the code was verified. It becomes one call from the app after the first sign-in (a Fidelia route
  that records the consent version for the signed-in phone key).
- **Money routes** keep asking for a fresh proof: `auth`'s step-up (`auth_time`, `amr`) and the online session check stay as they are.
- **Staging config:** remove the SMS variables from `platform.env.defaults`, `render*.yaml` and the other deploy files; `FIDELIA_SSO_*`
  becomes required.

### Apps (`djassa-App-user`, `djassa-App-retailer`)
- Platform mode is the only mode: `FIDELIA_AUTH_BASE` is required in `env/*`; the legacy repository path, the SMS-code screens and the
  "unavailable in platform mode" branches are deleted.
- Same flows and wording as the Scolaris and supermarket apps: sign up with a password, "a code will be sent on WhatsApp" message,
  activation with the code, sign in, forgotten password, change number, delete account. A person whose number is refused sees the same
  message as in the other apps.
- Tests of the legacy path are replaced by tests of the platform path (the customer app already has `auth_service_test.dart`).

### Consequences the owner accepts
- **A number that is not on WhatsApp cannot sign up.** The team can reject the request, and there is no SMS fallback any more.
- Every sign-in is password plus session, not a code: cheaper, and no SMS bill.
- Existing staging accounts are recreated; the four test accounts in `test_accounts` already include one Fidelia customer.

## Testing
- Server: the suite stays green after the removals; new tests for each person-creating route (success, `auth` refuses, `auth` down),
  for a token with no Fidelia role, for consent after first sign-in, and for the `account_number_changes` migration.
- Apps: widget and unit tests for the platform flows against a fake server; no legacy tests remain.
- Live on staging: deploy `fidelia`, sign up a customer from the app, activate it from the team inbox, sign in, earn and spend a point, enrol a
  shop as an agent, add a cashier, change a number, delete the account.

## Order of work
1. Server on a branch (`platform/fidelia-on-auth`), tests first. 2. Apps on their own branches. 3. Staging deploy, owner-run. 4. Live test.
Nothing is merged, pushed or deployed without the owner's yes.

## Left to the builder
Exact route replacements in the admin screens, the shape of the consent route, migration file names, wording of messages (copied from
the other apps).

## Added in planning (2026-12-15)
Plan: `docs/superpowers/plans/2026-12-15-fidelia-on-auth.md`.
- **The installer web app (`djassa-installer`, used by agents and admins) is in scope.** It signs in with the SMS code, so removing SMS would
  break it. The "Not goals" line about the admin web app is withdrawn for this app. It signs in with phone, password and, for admins,
  an authenticator code.
- **`auth` needs one line of configuration:** product `fidelia` gets `service_staff_roles = [merchant, cashier, agent]`. Fidelia admins are
  never created by Fidelia; a super admin creates them in `auth`.
- **Lookups, disabling, role revocation and session revocation by phone move to `auth`'s own admin**, because `auth` gives a product no way to
  turn a phone into a person id. Fidelia keeps only "enrol a merchant (with a shop)" and "enrol an agent".
- **The public partner (merchant) request no longer proves the number by SMS code.** The team already phones every applicant before approving.
- **No courtesy SMS** after enrolment or approval: the person receives the activation code from the team on WhatsApp.
- **Known limit:** `auth` refuses to enrol, as Fidelia staff, a number that already has an account in another product (`phone_taken`).
