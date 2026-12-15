/// Build-time configuration.
///
/// Values come from `--dart-define`, never from a file shipped in the APK and
/// never from a runtime-editable store: a merchant's device is not a trusted
/// environment, and an attacker who can rewrite the API host owns every sale
/// and token that follows.
///
/// Release build:
///   flutter build apk --release \
///     --dart-define=FIDELIA_API_BASE=https://api.fidelia.ci \
///     --dart-define=FIDELIA_AUTH_BASE=https://auth.<domain>
///
/// Local backend from the Android emulator:
///   flutter run --dart-define=FIDELIA_API_BASE=http://10.0.2.2:8000
library;

class Env {
  const Env._();

  /// Base URL of the Fidelia API, with no trailing slash and no `/api` suffix.
  /// The default points at the emulator loopback so a fresh checkout runs
  /// against a local backend without arguments; it is useless in production
  /// and `assertHttpsInRelease` refuses it in a release build.
  static const String apiBase = String.fromEnvironment(
    'FIDELIA_API_BASE',
    defaultValue: 'http://10.0.2.2:8000',
  );

  /// Base URL of the platform auth service (SSO), no trailing slash. Required: the app signs in, signs up, renews and resets the
  /// password there, and fidelia accepts only the tokens it issues. A build without it shows a configuration error, not a sign-in.
  /// Local: --dart-define=FIDELIA_AUTH_BASE=http://10.0.2.2:8080
  static const String authBase = String.fromEnvironment('FIDELIA_AUTH_BASE');

  /// What this build lacks to work, in words for the person who builds it, or null when nothing is missing.
  static String? missingConfiguration({String authBase = Env.authBase}) => authBase.trim().isEmpty
      ? 'Cette version n\'a pas d\'adresse pour la connexion (FIDELIA_AUTH_BASE). Reconstruisez l\'application avec '
          '--dart-define=FIDELIA_AUTH_BASE=<adresse du service de connexion>.'
      : null;

  /// Sign-in prefill for development, e.g.
  ///   --dart-define=FIDELIA_DEV_PHONE=0712345678
  /// Empty unless passed, and ignored in a release build, so no number can
  /// ship in an APK by accident.
  static const String _devPhone = String.fromEnvironment('FIDELIA_DEV_PHONE');

  static String get devPhone => isRelease ? '' : _devPhone;

  /// Reported with each error so a crash maps to the build that shipped it.
  /// Keep in step with `version:` in pubspec.yaml; the release script passes
  /// it as --dart-define=FIDELIA_APP_VERSION=<version>.
  static const String appVersion = String.fromEnvironment('FIDELIA_APP_VERSION', defaultValue: '0.1.0+1');

  /// Debug builds print errors instead of reporting them, unless asked with
  /// --dart-define=FIDELIA_REPORT_ERRORS=true (to test the pipeline locally).
  static const bool reportErrors = isRelease || bool.fromEnvironment('FIDELIA_REPORT_ERRORS');

  /// Firebase project of the offer alerts (lib/core/push/). From Firebase
  /// console > Project settings > Your apps (Android), passed at build time:
  ///   --dart-define=FIREBASE_API_KEY=... --dart-define=FIREBASE_APP_ID=...
  ///   --dart-define=FIREBASE_SENDER_ID=... --dart-define=FIREBASE_PROJECT_ID=...
  /// Without all four the app never contacts Firebase and the alerts screen
  /// says alerts are unavailable in this build. Not secrets: they identify the
  /// project, and Firebase restricts what an app key can do.
  static const String firebaseApiKey = String.fromEnvironment('FIREBASE_API_KEY');
  static const String firebaseAppId = String.fromEnvironment('FIREBASE_APP_ID');
  static const String firebaseSenderId = String.fromEnvironment('FIREBASE_SENDER_ID');
  static const String firebaseProjectId = String.fromEnvironment('FIREBASE_PROJECT_ID');

  static bool get pushConfigured =>
      firebaseApiKey.isNotEmpty && firebaseAppId.isNotEmpty && firebaseSenderId.isNotEmpty && firebaseProjectId.isNotEmpty;

  /// Wall-clock budget for a single request. 10s: long enough for a slow 2G
  /// round trip, short enough that a dead connection shows the retry state
  /// instead of a spinner the customer gives up on. A timed-out payment is
  /// safe to retry (same idempotency key).
  static const Duration requestTimeout = Duration(seconds: 10);

  /// Budget for establishing the TCP+TLS connection.
  static const Duration connectTimeout = Duration(seconds: 10);

  /// Whether this is a release build. `kReleaseMode` lives in foundation, but
  /// keeping the check here avoids a flutter import in pure-Dart core code.
  static const bool isRelease = bool.fromEnvironment('dart.vm.product');

  /// Fails fast at startup rather than leaking traffic.
  ///
  /// A release build that talks http would send bearer tokens and sales in
  /// clear over a shared cell. The Android network security config already
  /// refuses it at the platform level; this is the second lock, so a
  /// misconfigured build dies loudly at launch instead of silently failing
  /// every request later.
  static void assertHttpsInRelease() {
    if (!isRelease) return;
    final uri = Uri.tryParse(apiBase);
    if (uri == null || !uri.isScheme('https') || uri.host.isEmpty) {
      throw StateError(
        'Release builds require an https FIDELIA_API_BASE. '
        'Rebuild with --dart-define=FIDELIA_API_BASE=https://<host>',
      );
    }
  }
}
