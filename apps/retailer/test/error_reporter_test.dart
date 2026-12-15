import 'dart:convert';
import 'dart:io';

import 'package:fidelia_merchant/core/monitoring/error_reporter.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

/// Error reporting, against a stand-in for `app/api/client_events.py`.
void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  group('ErrorReporter', () {
    late Directory dir;

    setUp(() async => dir = await Directory.systemTemp.createTemp('fidelia-errors-'));
    tearDown(() => dir.delete(recursive: true));

    ErrorReporter reporter(http.Client inner) =>
        ErrorReporter(app: 'retailer', client: inner, directory: () async => dir, enabled: true, baseUrl: 'https://api.test.invalid');

    test('one bug hit many times is one report with a count, digits scrubbed', () async {
      final reports = <Map<String, Object?>>[];
      final r = reporter(MockClient((request) async {
        reports.add(jsonDecode(request.body) as Map<String, Object?>);
        return http.Response('{"accepted":1}', 202);
      }));
      final stack = StackTrace.fromString('#0      SyncService.flush (package:fidelia_merchant/core/data/sync_service.dart:88:5)\n');
      for (var i = 0; i < 3; i++) {
        r.record(StateError('sale for +2250700000002 of 150000 failed'), stack);
      }
      await r.flush();

      final body = reports.single;
      expect(body['app'], 'retailer');
      final events = body['events'] as List;
      expect(events, hasLength(1));
      final event = events.single as Map;
      expect(event['count'], 3);
      expect(event['message'], isNot(contains('0700000002')));
      expect(event['message'], isNot(contains('150000')));
      expect(event['stack'], contains('sync_service.dart:88:5'));

      // Delivered, so a second flush sends nothing.
      await r.flush();
      expect(reports, hasLength(1));
    });

    test('reports survive being offline, and a restart', () async {
      final offline = reporter(MockClient((_) async => throw const SocketException('offline')));
      offline.record(StateError('boom'), StackTrace.fromString('#0 main (file.dart:1:1)'));
      await offline.flush();
      await Future<void>.delayed(const Duration(milliseconds: 2100)); // the debounced save

      final received = <http.Request>[];
      final next = reporter(MockClient((request) async {
        received.add(request);
        return http.Response('{}', 202);
      }));
      await next.flush();
      expect(received, hasLength(1));
      expect(received.single.url.path, '/api/client-events');
    });
  });
}
