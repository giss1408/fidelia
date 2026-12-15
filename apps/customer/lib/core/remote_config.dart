import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';

// What the server says to this build at startup: the oldest build still allowed, where to update, and which features are switched off.
// The same file in every com_regisse app (contract: platform/docs/app-config.md). Without an answer nothing is blocked or hidden.

@immutable
class RemoteConfig {
  const RemoteConfig({this.minBuild = 0, this.updateUrl, this.features = const {}});

  /// Blocks nothing and hides nothing.
  static const open = RemoteConfig();

  final int minBuild;
  final Uri? updateUrl;
  final Map<String, bool> features;

  /// Never throws: whatever this build does not understand is left out.
  factory RemoteConfig.fromJson(Object? json) {
    if (json is! Map) return open;
    final min = json['min_build'];
    final link = json['update_url'];
    final switches = json['features'];
    final url = link is String ? Uri.tryParse(link) : null;
    return RemoteConfig(
      minBuild: min is int ? min : 0,
      updateUrl: url != null && url.isScheme('https') && url.host.isNotEmpty ? url : null,
      features: {
        if (switches is Map)
          for (final e in switches.entries)
            if (e.key is String && e.value is bool) e.key as String: e.value as bool,
      },
    );
  }

  bool requiresUpdate(int build) => build < minBuild;

  /// A feature the server does not name is on.
  bool isEnabled(String feature) => features[feature] ?? true;
}

/// The platform name the server knows: `android`, `ios` or `web`.
String get clientPlatform => kIsWeb ? 'web' : defaultTargetPlatform.name.toLowerCase();

/// Hands the answer to the screens: `RemoteConfigScope.of(context).isEnabled('...')`.
class RemoteConfigScope extends InheritedWidget {
  const RemoteConfigScope({super.key, required this.config, required super.child});

  final RemoteConfig config;

  /// [RemoteConfig.open] where there is no gate above (tests, previews).
  static RemoteConfig of(BuildContext context) => context.dependOnInheritedWidgetOfExactType<RemoteConfigScope>()?.config ?? RemoteConfig.open;

  @override
  bool updateShouldNotify(RemoteConfigScope oldWidget) => !identical(config, oldWidget.config);
}

/// Wraps the whole app. Shows it at once, asks the server once, and replaces it with the update notice only when this build is too old.
class UpdateGate extends StatefulWidget {
  const UpdateGate({
    super.key,
    required this.load,
    required this.buildNumber,
    required this.title,
    required this.message,
    required this.button,
    required this.openUrl,
    required this.child,
    this.theme,
    this.timeout = const Duration(seconds: 10),
  });

  /// The decoded body of `GET .../app-config`.
  final Future<Object?> Function() load;
  final int buildNumber;
  final String title, message, button;
  final Future<void> Function(Uri url) openUrl;
  final Widget child;
  final ThemeData? theme;
  final Duration timeout;

  @override
  State<UpdateGate> createState() => _UpdateGateState();
}

class _UpdateGateState extends State<UpdateGate> {
  RemoteConfig _config = RemoteConfig.open;

  @override
  void initState() {
    super.initState();
    _ask();
  }

  Future<void> _ask() async {
    try {
      final config = RemoteConfig.fromJson(await widget.load().timeout(widget.timeout));
      if (mounted) setState(() => _config = config);
    } catch (_) {
      // Offline, too slow or an older server: the app stays as it is.
    }
  }

  @override
  Widget build(BuildContext context) {
    if (!_config.requiresUpdate(widget.buildNumber)) {
      return RemoteConfigScope(config: _config, child: widget.child);
    }
    final url = _config.updateUrl;
    return MaterialApp(
      debugShowCheckedModeBanner: false,
      theme: widget.theme,
      home: Scaffold(
        body: SafeArea(
          child: Center(
            child: SingleChildScrollView(
              padding: const EdgeInsets.all(24),
              child: ConstrainedBox(
                constraints: const BoxConstraints(maxWidth: 420),
                child: Column(mainAxisSize: MainAxisSize.min, children: [
                  const Icon(Icons.system_update_outlined, size: 56),
                  const SizedBox(height: 16),
                  Builder(builder: (context) => Text(widget.title, style: Theme.of(context).textTheme.headlineSmall, textAlign: TextAlign.center)),
                  const SizedBox(height: 8),
                  Text(widget.message, textAlign: TextAlign.center),
                  if (url != null) ...[
                    const SizedBox(height: 24),
                    FilledButton(onPressed: () => _open(url), child: Text(widget.button)),
                  ],
                ]),
              ),
            ),
          ),
        ),
      ),
    );
  }

  Future<void> _open(Uri url) async {
    try {
      await widget.openUrl(url);
    } catch (_) {
      // No app can open the link: the notice stays on screen.
    }
  }
}
