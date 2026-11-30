import 'package:fidelia_merchant/core/providers.dart';
import 'package:fidelia_merchant/core/remote_config.dart';
import 'package:fidelia_merchant/features/demo/demo_mode.dart';
import 'package:fidelia_merchant/features/home_screen.dart';
import 'package:fidelia_merchant/l10n/strings.dart';
import 'package:fidelia_merchant/ui/theme.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:sqflite_common_ffi/sqflite_ffi.dart';

/// The merchant home on the demo's in-memory shop, with the features in [off] switched off by the server.
Future<void> _pump(WidgetTester tester, {Set<String> off = const {}}) async {
  tester.view.physicalSize = const Size(1080, 3600);
  tester.view.devicePixelRatio = 2.625;
  addTearDown(tester.view.reset);
  final container = createDemoContainer(onExit: () {});
  addTearDown(container.dispose);
  await tester.runAsync(() async {
    // The home screen expects the ledger to be open (main.dart shows a splash until it is).
    await container.read(databaseProvider.future);
    await tester.pumpWidget(RemoteConfigScope(
      config: RemoteConfig(features: {for (final name in off) name: false}),
      child: UncontrolledProviderScope(
        key: ObjectKey(container),
        container: container,
        child: MaterialApp(theme: fideliaTheme(), home: const HomeScreen()),
      ),
    ));
    await Future<void>.delayed(const Duration(milliseconds: 300));
  });
  // The in-memory ledger answers on real async IO.
  for (var i = 0; i < 5; i++) {
    await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 100)));
    await tester.pump(const Duration(milliseconds: 100));
  }
}

void main() {
  setUpAll(() {
    sqfliteFfiInit();
    databaseFactory = databaseFactoryFfi;
  });

  testWidgets('collecting and deals are offered when the server says nothing', (tester) async {
    await _pump(tester);
    expect(find.text(Strings.collect), findsOneWidget);
    expect(find.text(Strings.myDeals), findsOneWidget);
  });

  testWidgets('collect_payment off hides collecting, recording a sale stays', (tester) async {
    await _pump(tester, off: {'collect_payment'});
    expect(find.text(Strings.collect), findsNothing);
    expect(find.text(Strings.recordSale), findsOneWidget);
    expect(find.text(Strings.myDeals), findsOneWidget);
  });

  testWidgets('deals off hides deals, customer points stay', (tester) async {
    await _pump(tester, off: {'deals'});
    expect(find.text(Strings.myDeals), findsNothing);
    expect(find.text(Strings.customerPoints), findsOneWidget);
    expect(find.text(Strings.collect), findsOneWidget);
  });
}
