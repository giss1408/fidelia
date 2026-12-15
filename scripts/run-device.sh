#!/usr/bin/env bash
# Run the customer app on a USB-connected Android device against a backend on
# this machine.
#
# Usage: scripts/run-device.sh [backend port] [extra flutter run args...]
#
# `adb reverse` makes the phone's own localhost:PORT tunnel back to this
# machine over USB: no shared Wi-Fi needed, traffic never leaves the cable.
# (10.0.2.2 is emulator-only and does NOT work on a physical device.)
#
# The sign-in form is prefilled with 0700000001 (any number works: a customer account is created on first sign-in). Run the backend
# with OTP_DEV_ECHO=1 and the SMS code is filled in too. Override with
# FIDELIA_DEV_PHONE.
set -euo pipefail

PORT="${1:-8002}"
shift || true
cd "$(dirname "$0")/.."

# The auth service the app signs in at (e.g. http://localhost:8080 through adb reverse, or the staging https address).
if [ -z "${FIDELIA_AUTH_BASE:-}" ]; then
  echo "error: set FIDELIA_AUTH_BASE to the auth service's address." >&2
  exit 2
fi

if ! adb get-state >/dev/null 2>&1; then
  echo "error: no device over adb. Enable USB debugging and check 'adb devices'." >&2
  exit 1
fi

echo "Tunnelling device localhost:$PORT -> this machine's $PORT"
adb reverse "tcp:$PORT" "tcp:$PORT"

# Cleartext to localhost is permitted in debug builds only, and only for
# loopback (see android/app/src/debug/res/xml/network_security_config.xml).
exec flutter run \
  --dart-define=FIDELIA_API_BASE="http://localhost:$PORT" \
  --dart-define=FIDELIA_AUTH_BASE="$FIDELIA_AUTH_BASE" \
  --dart-define=FIDELIA_DEV_PHONE="${FIDELIA_DEV_PHONE:-0700000001}" \
  "$@"
