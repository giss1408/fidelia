import 'package:fidelia_merchant/core/config/env.dart';
import 'package:fidelia_merchant/features/configuration_error.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test('a build without the auth service address is a configuration error, not a sign-in screen', () {
    expect(Env.missingConfiguration(authBase: ''), contains('FIDELIA_AUTH_BASE'));
    expect(Env.missingConfiguration(authBase: 'https://auth.example.invalid'), isNull);
  });

  testWidgets('the configuration error names what is missing and offers no way to sign in', (tester) async {
    await tester.pumpWidget(const ConfigurationErrorApp(message: 'FIDELIA_AUTH_BASE manque'));
    expect(find.textContaining('FIDELIA_AUTH_BASE'), findsOneWidget);
    expect(find.byType(TextField), findsNothing);
  });
}
