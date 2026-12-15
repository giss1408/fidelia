import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:fidelia_merchant/core/remote_config.dart';

void main() {
  group('what the server says', () {
    test('minimum build, link and switches', () {
      final c = RemoteConfig.fromJson(const {'min_build': 3, 'update_url': 'https://example.com/get', 'features': {'pay': false}});
      expect(c.updateUrl, Uri.parse('https://example.com/get'));
      expect(c.isEnabled('pay'), isFalse);
      expect(c.requiresUpdate(2), isTrue);
      expect(c.requiresUpdate(3), isFalse);
    });

    test('a feature the server does not name stays on', () {
      expect(RemoteConfig.fromJson(const {'features': <String, Object?>{}}).isEnabled('pay'), isTrue);
      expect(RemoteConfig.open.isEnabled('pay'), isTrue);
    });

    test('what the app does not understand is ignored', () {
      final c = RemoteConfig.fromJson(const {'min_build': '9', 'update_url': 7, 'features': {'pay': 'no', 'deals': false}, 'new_thing': [1]});
      expect(c.requiresUpdate(0), isFalse);
      expect(c.updateUrl, isNull);
      expect(c.isEnabled('pay'), isTrue);
      expect(c.isEnabled('deals'), isFalse);
    });

    test('a body that is not an object blocks and hides nothing', () {
      for (final body in <Object?>[null, '<html>captive portal</html>', 42, <Object?>[1]]) {
        final c = RemoteConfig.fromJson(body);
        expect(c.requiresUpdate(0), isFalse, reason: '$body');
        expect(c.isEnabled('pay'), isTrue, reason: '$body');
      }
    });

    test('only an https link is kept', () {
      for (final url in ['http://example.com', 'javascript:alert(1)', 'market://details?id=x', 'https://', 'get']) {
        expect(RemoteConfig.fromJson({'update_url': url}).updateUrl, isNull, reason: url);
      }
    });
  });

  group('at startup', () {
    testWidgets('the app opens at once, without waiting for the answer', (tester) async {
      await tester.pumpWidget(_gate(() => Completer<Object?>().future));
      expect(find.text('pay on'), findsOneWidget);
      await tester.pump(const Duration(seconds: 11));
    });

    testWidgets('the answer arriving keeps the screen and what was typed', (tester) async {
      final answer = Completer<Object?>();
      await tester.pumpWidget(_gate(() => answer.future));
      await tester.enterText(find.byType(TextField), '2500');
      answer.complete({'features': {'pay': false}});
      await tester.pump();
      await tester.pump();
      expect(find.text('pay off'), findsOneWidget);
      expect(find.text('2500'), findsOneWidget);
    });

    testWidgets('an old build is asked to update and the link opens', (tester) async {
      final opened = <Uri>[];
      await tester.pumpWidget(_gate(() async => {'min_build': 2, 'update_url': 'https://example.com/get'}, opened: opened));
      await tester.pumpAndSettle();
      expect(find.text('Mise à jour'), findsOneWidget);
      expect(find.text('Mettez à jour.'), findsOneWidget);
      expect(find.byType(TextField), findsNothing);
      await tester.tap(find.text('Installer'));
      expect(opened, [Uri.parse('https://example.com/get')]);
    });

    testWidgets('without a link there is no button', (tester) async {
      await tester.pumpWidget(_gate(() async => {'min_build': 2}));
      await tester.pumpAndSettle();
      expect(find.text('Mettez à jour.'), findsOneWidget);
      expect(find.text('Installer'), findsNothing);
    });

    testWidgets('a link that cannot open does not crash the screen', (tester) async {
      await tester.pumpWidget(UpdateGate(
        load: () async => {'min_build': 2, 'update_url': 'https://example.com/get'},
        buildNumber: 1,
        title: 'Mise à jour',
        message: 'Mettez à jour.',
        button: 'Installer',
        openUrl: (_) async => throw StateError('no browser'),
        child: const _App(),
      ));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Installer'));
      await tester.pump();
      expect(tester.takeException(), isNull);
      expect(find.text('Mettez à jour.'), findsOneWidget);
    });

    testWidgets('the current build is left alone', (tester) async {
      await tester.pumpWidget(_gate(() async => {'min_build': 2}, build: 2));
      await tester.pumpAndSettle();
      expect(find.text('pay on'), findsOneWidget);
    });

    testWidgets('an error blocks and hides nothing', (tester) async {
      await tester.pumpWidget(_gate(() async => throw StateError('offline')));
      await tester.pumpAndSettle();
      expect(tester.takeException(), isNull);
      expect(find.text('pay on'), findsOneWidget);
    });

    testWidgets('an answer after the time limit is ignored', (tester) async {
      final answer = Completer<Object?>();
      await tester.pumpWidget(_gate(() => answer.future));
      await tester.pump(const Duration(seconds: 11));
      answer.complete({'min_build': 99});
      await tester.pumpAndSettle();
      expect(find.text('pay on'), findsOneWidget);
    });

    testWidgets('a screen shown without the gate has every feature on', (tester) async {
      await tester.pumpWidget(const _App());
      expect(find.text('pay on'), findsOneWidget);
    });
  });
}

Widget _gate(Future<Object?> Function() load, {int build = 1, List<Uri>? opened}) => UpdateGate(
      load: load,
      buildNumber: build,
      title: 'Mise à jour',
      message: 'Mettez à jour.',
      button: 'Installer',
      openUrl: (url) async => opened?.add(url),
      child: const _App(),
    );

class _App extends StatelessWidget {
  const _App();

  @override
  Widget build(BuildContext context) => MaterialApp(
        home: Builder(
          builder: (context) => Scaffold(
            body: Column(children: [Text(RemoteConfigScope.of(context).isEnabled('pay') ? 'pay on' : 'pay off'), const TextField()]),
          ),
        ),
      );
}
