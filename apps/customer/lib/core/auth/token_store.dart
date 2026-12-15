import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:regisse_auth/regisse_auth.dart' as shared;

// What a token says about itself, and the token logic, live in `regisse_auth`, shared with every app that signs in at the platform.
export 'package:regisse_auth/regisse_auth.dart' show isTokenExpired, jwtExpiry, jwtMustChangePassword;

/// Keeps the tokens in the Android Keystore. Not `SharedPreferences`: that is a plain file, readable by adb backup on older devices,
/// by root, and by any device-management tool. `encryptedSharedPreferences` backs the store with AES-256-GCM (API 23+; below that
/// the plugin falls back to its older scheme, which is why the app also refuses cloud backup).
class TokenStore extends shared.TokenStore {
  TokenStore({FlutterSecureStorage? storage})
      : super(_Keystore(storage ?? const FlutterSecureStorage(aOptions: AndroidOptions(encryptedSharedPreferences: true))));
}

class _Keystore implements shared.KeyValueStore {
  _Keystore(this._storage);

  final FlutterSecureStorage _storage;

  @override
  Future<String?> read(String key) => _storage.read(key: key);

  @override
  Future<void> write(String key, String value) => _storage.write(key: key, value: value);

  @override
  Future<void> delete(String key) => _storage.delete(key: key);
}
