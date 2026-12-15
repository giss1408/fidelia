import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:fidelia_user/core/auth/auth_repository.dart';
import 'package:fidelia_user/core/auth/token_store.dart';
import 'package:fidelia_user/core/net/api_client.dart';
import 'package:fidelia_user/core/net/api_exception.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

/// How a session survives: renewal at the auth service, replayed once on a 401, never ended by a dead cell.
void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  late List<http.Request> fideliaSent;
  late List<http.Request> authSent;
  late http.Response Function(http.Request) fideliaReply;
  late http.Response Function(http.Request) authReply;
  late TokenStore store;
  late int unauthorizedCalls;
  late AuthRepository auth;
  late ApiClient client;

  http.Response json(Object body, [int status = 200]) =>
      http.Response(jsonEncode(body), status, headers: {'content-type': 'application/json'});

  Map<String, Object?> pair(String access, String refresh) =>
      {'access_token': access, 'refresh_token': refresh, 'token_type': 'bearer', 'expires_in': 3600, 'phone_masked': '07 •• •• 00 02'};

  setUp(() {
    FlutterSecureStorage.setMockInitialValues({});
    fideliaSent = [];
    authSent = [];
    unauthorizedCalls = 0;
    store = TokenStore();
    authReply = (_) => json(pair('fresh', 'refresh-2'));
    fideliaReply = (_) => json({'ok': true});
    final authClient = ApiClient(
      inner: MockClient((request) async {
        authSent.add(request);
        return authReply(request);
      }),
      tokenProvider: store.readToken,
      baseUrl: 'https://auth.test.invalid',
    );
    client = ApiClient(
      inner: MockClient((request) async {
        fideliaSent.add(request);
        return fideliaReply(request);
      }),
      tokenProvider: store.readToken,
      onRefresh: () => auth.refresh(),
      onUnauthorized: () async {
        unauthorizedCalls++;
        await store.clear();
      },
      baseUrl: 'https://api.test.invalid',
    );
    auth = AuthRepository(client: client, authClient: authClient, tokenStore: store);
  });

  test('the catalogue is read signed out; the customer\'s own data is not', () async {
    fideliaReply = (_) => json(<Object?>[]);
    expect(await client.getJsonList('/api/deals', optionalAuth: true), isEmpty);
    expect(fideliaSent.single.headers.containsKey('Authorization'), isFalse);
    expect(() => client.getJson('/api/customer/loyalty'), throwsA(isA<UnauthorizedException>()));

    // Signed in, the same call carries the token (a shop page shows my points).
    await store.save(token: 'access-1', refreshToken: 'refresh-1', username: 'x');
    await client.getJsonList('/api/deals', optionalAuth: true);
    expect(fideliaSent.last.headers['Authorization'], 'Bearer access-1');
  });

  test('a 401 renews the session at auth once and replays the request', () async {
    await store.save(token: 'stale', refreshToken: 'refresh-1', username: 'x');
    fideliaReply = (r) => r.headers['Authorization'] == 'Bearer fresh' ? json({'ok': true}) : json({'detail': 'expired'}, 401);

    expect(await client.getJson('/api/merchant/deals'), {'ok': true});
    expect(fideliaSent.map((r) => r.url.path), ['/api/merchant/deals', '/api/merchant/deals']);
    expect(authSent.single.url.path, '/v1/refresh');
    expect(await store.readRefreshToken(), 'refresh-2');
    expect(unauthorizedCalls, 0);
  });

  test('concurrent renewals share one refresh: a second use would be read as theft', () async {
    await store.save(token: 'stale', refreshToken: 'refresh-1', username: 'x');
    final gate = Completer<void>();
    var refreshes = 0;
    final slowAuth = ApiClient(
      inner: MockClient((request) async {
        refreshes++;
        await gate.future;
        return json(pair('fresh', 'refresh-2'));
      }),
      tokenProvider: store.readToken,
      baseUrl: 'https://auth.test.invalid',
    );
    auth = AuthRepository(client: client, authClient: slowAuth, tokenStore: store);

    final both = Future.wait([auth.refresh(), auth.refresh()]);
    gate.complete();
    expect(await both, [true, true]);
    expect(refreshes, 1);
  });

  test('a refused renewal ends the session', () async {
    await store.save(token: 'stale', refreshToken: 'revoked', username: 'x');
    fideliaReply = (_) => json({'detail': 'expired'}, 401);
    authReply = (_) => json({'detail': 'invalid_refresh'}, 401);

    await expectLater(client.getJson('/api/merchant/deals'), throwsA(isA<UnauthorizedException>()));
    expect(unauthorizedCalls, 1);
    expect(await store.readRefreshToken(), isNull);
  });

  test('offline renewal keeps the session: a dead cell never signs anyone out', () async {
    await store.save(token: 'stale', refreshToken: 'refresh-1', username: 'x');
    fideliaReply = (_) => json({'detail': 'expired'}, 401);
    authReply = (_) => throw const SocketException('no route');

    await expectLater(client.getJson('/api/merchant/deals'), throwsA(isA<NetworkException>()));
    expect(unauthorizedCalls, 0);
    expect(await store.readRefreshToken(), 'refresh-1');
  });

  test('sign-out revokes at auth and wipes the device', () async {
    await store.save(token: 'access', refreshToken: 'refresh-1', username: 'x');
    authReply = (_) => http.Response('', 204);
    await auth.signOut();
    expect(authSent.single.url.path, '/v1/logout');
    expect(jsonDecode(authSent.single.body), {'refresh_token': 'refresh-1'});
    expect(await store.readToken(), isNull);
    expect(fideliaSent, isEmpty);
  });
}
