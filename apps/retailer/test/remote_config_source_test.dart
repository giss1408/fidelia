import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:fidelia_merchant/core/config/env.dart';
import 'package:fidelia_merchant/core/net/api_exception.dart';
import 'package:fidelia_merchant/core/remote_config.dart';
import 'package:fidelia_merchant/core/remote_config_source.dart';

void main() {
  test('reads the build number the release passes in', () {
    expect(buildNumberOf('0.1.0+37'), 37);
  });

  test('a version without a build number is never asked to update', () {
    final strict = RemoteConfig.fromJson(const {'min_build': 1000000});
    for (final version in ['0.1.0', '0.1.0+', '0.1.0+x', '']) {
      expect(strict.requiresUpdate(buildNumberOf(version)), isFalse, reason: version);
    }
  });

  test('a plain build reports the version in pubspec.yaml', () {
    final line = File('pubspec.yaml').readAsLinesSync().firstWhere((l) => l.startsWith('version:'));
    expect(Env.appVersion, line.split(':').last.trim());
  });

  test('asks for this app and platform, without signing in', () async {
    http.BaseRequest? sent;
    final body = await fetchRemoteConfig(inner: MockClient((request) async {
      sent = request;
      return http.Response('{"min_build": 4}', 200, headers: {'content-type': 'application/json'});
    }));
    expect(body, {'min_build': 4});
    expect(sent!.url.path, '/api/app-config');
    expect(sent!.url.queryParameters, {'app': 'retailer', 'platform': 'android'});
    expect(sent!.headers.keys.map((k) => k.toLowerCase()), isNot(contains('authorization')));
  });

  test('an error status is a failure for the gate to ignore', () async {
    final server = MockClient((_) async => http.Response('{}', 404));
    await expectLater(fetchRemoteConfig(inner: server), throwsA(isA<ApiException>()));
  });
}
