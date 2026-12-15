import 'dart:convert';
import 'dart:io';

import 'package:fidelia_user/core/net/api_client.dart';
import 'package:fidelia_user/core/personal_lists.dart';
import 'package:fidelia_user/core/providers.dart';
import 'package:fidelia_user/core/remote_config.dart';
import 'package:fidelia_user/features/shell.dart';
import 'package:fidelia_user/features/venue_screen.dart';
import 'package:fidelia_user/l10n/strings.dart';
import 'package:fidelia_user/ui/theme.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

class _SignedOut extends SessionNotifier {
  @override
  SessionState build() => const SessionState(hasSession: false, checked: true);
}

/// A server with one shop that takes payment, and nothing else.
final _server = MockClient((request) async {
  if (request.url.path == '/api/venues/7') {
    return http.Response(
      jsonEncode({'id': 7, 'category': 'maquis', 'name': 'Chez Awa', 'commune': 'Abobo', 'points_per_100': 1, 'accepts_payment': true}),
      200,
      headers: {'content-type': 'application/json'},
    );
  }
  return http.Response('{"detail":"not found"}', 404, headers: {'content-type': 'application/json'});
});

Future<void> _pump(WidgetTester tester, Widget screen, {Set<String> off = const {}}) async {
  tester.view.physicalSize = const Size(1080, 3200);
  tester.view.devicePixelRatio = 2.5;
  addTearDown(tester.view.reset);
  final dir = Directory.systemTemp.createTempSync('fidelia_switches_');
  await tester.pumpWidget(RemoteConfigScope(
    config: RemoteConfig(features: {for (final name in off) name: false}),
    child: ProviderScope(
      key: UniqueKey(),
      overrides: [
        apiClientProvider.overrideWithValue(ApiClient(inner: _server, tokenProvider: () async => null, baseUrl: 'http://x')),
        sessionProvider.overrideWith(_SignedOut.new),
        personalDirectoryProvider.overrideWithValue(() async => dir),
      ],
      child: MaterialApp(theme: fideliaTheme(), home: screen),
    ),
  ));
  for (var i = 0; i < 5; i++) {
    await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 20)));
    await tester.pump(const Duration(milliseconds: 100));
  }
}

void main() {
  testWidgets('paying and deals are offered when the server says nothing', (tester) async {
    await _pump(tester, const AppShell());
    expect(find.text(Strings.scan), findsOneWidget);
    expect(find.text(Strings.quickScan), findsOneWidget);
    expect(find.text(Strings.tabDeals), findsNWidgets(2), reason: 'the tab and the home shortcut');
  });

  testWidgets('pay off hides every way to start a payment on the home screen', (tester) async {
    await _pump(tester, const AppShell(), off: {'pay'});
    expect(find.text(Strings.scan), findsNothing);
    expect(find.text(Strings.quickScan), findsNothing);
    expect(find.text(Strings.tabDeals), findsNWidgets(2));
    expect(tester.takeException(), isNull);
  });

  testWidgets('deals off hides the deals tab and its shortcuts', (tester) async {
    await _pump(tester, const AppShell(), off: {'deals'});
    expect(find.text(Strings.tabDeals), findsNothing);
    expect(find.text(Strings.quickDeals), findsNothing);
    expect(find.byIcon(Icons.local_offer_rounded), findsNothing);
    expect(find.text(Strings.featuredDealsHome), findsNothing);
    expect(find.text(Strings.scan), findsOneWidget);
    expect(tester.takeException(), isNull);
  });

  testWidgets('pay off removes the pay button of a shop', (tester) async {
    await _pump(tester, const VenueScreen(venueId: 7));
    expect(find.text(Strings.scanToPay), findsOneWidget);
    await _pump(tester, const VenueScreen(venueId: 7), off: {'pay'});
    expect(find.text('Chez Awa'), findsWidgets);
    expect(find.text(Strings.scanToPay), findsNothing);
  });
}
