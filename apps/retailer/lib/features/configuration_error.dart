import 'package:flutter/material.dart';

/// Shown instead of the app when the build lacks what it needs to work (see `Env.missingConfiguration`). It offers no way to sign in:
/// a build that cannot reach the auth service must say so, not look like a wrong password.
class ConfigurationErrorApp extends StatelessWidget {
  const ConfigurationErrorApp({super.key, required this.message});

  final String message;

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      debugShowCheckedModeBanner: false,
      home: Scaffold(
        body: SafeArea(
          child: Padding(
            padding: const EdgeInsets.all(24),
            child: Column(
              mainAxisAlignment: MainAxisAlignment.center,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Icon(Icons.build_circle_outlined, size: 48),
                const SizedBox(height: 16),
                Text('Application mal configurée', style: Theme.of(context).textTheme.titleLarge),
                const SizedBox(height: 12),
                Text(message),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
