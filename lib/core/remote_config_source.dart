import 'package:http/http.dart' as http;

import 'net/api_client.dart';
import 'remote_config.dart';

/// The build number of this APK, read from the version the release script passes in (`1.2.0+37`). A version without one is never
/// asked to update.
int buildNumberOf(String version) {
  final plus = version.lastIndexOf('+');
  return (plus < 0 ? null : int.tryParse(version.substring(plus + 1))) ?? 0x7fffffff;
}

/// Asks the server once at startup, without signing in. A failure is for [UpdateGate] to ignore.
Future<Object?> fetchRemoteConfig({http.Client? inner}) async {
  final client = ApiClient(inner: inner, tokenProvider: () async => null);
  try {
    return await client.getJson('/api/app-config', query: {'app': 'retailer', 'platform': clientPlatform}, authenticated: false);
  } finally {
    client.close();
  }
}
