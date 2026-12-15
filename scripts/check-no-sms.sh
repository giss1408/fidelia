#!/usr/bin/env bash
# Fidelia sends no SMS and signs nobody in itself: fails (exit 1) when a tracked file still names an SMS provider, a sign-in code setting
# or the test numbers. CHANGELOG.md (history), docs/superpowers (the design and plan that removed them) and the old Alembic migrations (they
# created the tables later dropped) may say so.
set -euo pipefail
cd "$(dirname "$0")/.."
pattern='ORANGE_(CLIENT|SENDER|DR)|AT_API_KEY|AT_USERNAME|AFRICASTALKING|africastalking|OTP_[A-Z_]+|TEST_OTP_NUMBERS|FIDELIA_REJECT_ROLELESS|FIDELIA_DEMO_LOGIN|otp_request|otp_verify|otp_sender'
hits=$(git ls-files -z | grep -zvE '^(docs/superpowers/|CHANGELOG\.md$|scripts/check-no-sms\.sh$|backend-api/alembic/versions/|backend-api/tests/test_no_sms\.py$)' | xargs -0 grep -InE "$pattern" 2>/dev/null || true)
if [ -n "$hits" ]; then
  echo "SMS or sign-in-code leftovers:" >&2
  echo "$hits" >&2
  exit 1
fi
echo "no SMS leftovers"
