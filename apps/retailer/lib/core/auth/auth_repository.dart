import 'package:regisse_auth/regisse_auth.dart' hide jwtRole, maskPhone;
import 'package:regisse_auth/regisse_auth.dart' as regisse show maskPhone;

import '../net/api_client.dart';
import '../net/api_exception.dart';

/// A recovery action failed; [message] is ready to show.
class AccountActionException implements Exception {
  const AccountActionException(this.message);
  final String message;

  @override
  String toString() => message;
}

/// Outcome of a sign-in attempt, as something the UI can render directly.
sealed class SignInResult {
  const SignInResult();
}

class SignInSuccess extends SignInResult {
  const SignInSuccess(this.username);

  /// The masked phone number, shown as the account name.
  final String username;
}

/// Wrong or expired code, or (merchant app) a number with no shop. Distinct
/// from [SignInUnavailable] so the UI can say why instead of "no connection".
class SignInRejected extends SignInResult {
  const SignInRejected(this.message);
  final String message;
}

/// The server could not be reached, or it failed. Sign-in is the one operation
/// that cannot be queued offline: without a token there is nothing to queue
/// against.
class SignInUnavailable extends SignInResult {
  const SignInUnavailable(this.message);
  final String message;
}

/// Sign-in with phone number + password, session renewal, sign-out, all at the platform auth service (SSO).
///
/// The service issues a short-lived access token and a single-use refresh token; both live in [TokenStore]. An expired access token is
/// renewed with [refresh] before or after the request that needs it (see `providers.dart`). Fidelia's API only receives the access
/// token the service issued.
///
/// A shop's login is created at enrolment, without a password: the merchant asks for one ([requestPassword]), the service sends a
/// temporary one on WhatsApp, and the first session must replace it ([changePassword]). The same request covers a forgotten password.
class AuthRepository {
  AuthRepository({required ApiClient client, required TokenStore tokenStore, required ApiClient authClient})
      : _client = client,
        _tokenStore = tokenStore {
    _service = AuthClient(
      // The app's own HTTP client carries the token for calls made as the signed-in person, and keeps its own error types.
      (path, body, {bearer, signedIn = false}) =>
          authClient.postJson(path, body: body, authenticated: signedIn, unauthorizedEndsSession: !signedIn),
      product: _product,
      app: appRole,
    );
    _keeper = SessionKeeper(auth: _service, store: tokenStore, isRefusal: (e) => e is ClientErrorException);
  }

  /// The platform auth service: sign-in, renewal, sign-out, password reset and change, step-up and number change go there.
  late final AuthClient _service;
  late final SessionKeeper _keeper;

  /// Set by [confirmNumberChange] in auth mode: when the change takes effect if the service applies a security delay (24 h), else null.
  DateTime? numberChangeScheduledFor;

  /// The temporary password just typed to sign in, kept in memory only so the forced "choose a new password" step can send it as
  /// the current one (the auth service wants it; fidelia's own endpoint did not).
  String? _signInPassword;

  static const _product = 'fidelia';

  /// The session this app opens.
  /// Needs the merchant role, granted by an admin with the shop's venue.
  static const appRole = 'merchant';

  final ApiClient _client;
  final TokenStore _tokenStore;

  /// Whether this device holds a session: a live access token, or a refresh
  /// token that can mint one. The server stays the authority; a refused
  /// refresh clears the session.
  Future<bool> hasValidSession() => _keeper.hasValidSession();

  Future<String?> currentUsername() => _tokenStore.readUsername();

  static const _unusable = 'La reponse du serveur est inutilisable';

  /// Exchanges the number and password for a session.
  Future<SignInResult> signIn({required String phone, required String password}) => _authSignIn(phone, password);

  /// Asks the team for a temporary password, sent on WhatsApp to [phone]: the
  /// first one for a new shop login, or a forgotten one. Returns the server's
  /// answer, which never says whether the number has an account.
  Future<String> requestPassword(String phone) => _action(() async {
        final body = await _service.requestPasswordReset(phone);
        return body['message'] as String? ?? '';
      });

  /// Sets a new password. [current] is omitted right after signing in with a
  /// temporary password. The server's new token pair replaces the stored
  /// one, which no longer carries the `pc` claim.
  Future<void> changePassword({String? current, required String newPassword}) => _action(() async {
        final currentPassword = current ?? _signInPassword;
        if (currentPassword == null) throw const AccountActionException('Saisissez votre mot de passe actuel.');
        await _service.changePassword(current: currentPassword, next: newPassword);
        _signInPassword = null;
        // The service answers with nothing to store: renew, which issues a token without the "must change" mark.
        if (!await refresh()) throw const AccountActionException(_unusable);
      });

  /// Renews the access token. True when a new one is stored; false when the
  /// server refused the refresh token (the session is over). Throws
  /// [NetworkException] or [ServerErrorException] when the server could not
  /// say, so being offline never signs anyone out.
  Future<bool> refresh() => _keeper.refresh();

  // --- Sign-in through the platform auth service ----------------------------

  Future<SignInResult> _authSignIn(String phone, String password) async {
    final digits = phone.replaceAll(RegExp(r'\D'), '');
    try {
      final tokens = await _service.login(phone: phone, password: password);
      await _keeper.keepTokens(tokens, username: maskPhone(digits));
      _signInPassword = tokens.mustChangePassword ? password : null;
      return SignInSuccess(await currentUsername() ?? '');
    } on UnusableAnswer {
      return const SignInUnavailable(_unusable);
    } on ClientErrorException catch (error) {
      return SignInRejected(switch (error.detail) {
        'invalid_credentials' => 'Numero ou mot de passe incorrect.',
        'not_activated' => 'Ce compte n\'est pas encore active. Demandez le code a Fidelia.',
        'account_blocked' => 'Ce compte est suspendu. Contactez Fidelia.',
        'no_access_to_app' => 'Ce numero n\'est enregistre dans aucun commerce. Contactez Fidelia, ou le gerant si vous y travaillez.',
        'login_locked' => 'Trop d\'essais. Reessayez dans 15 minutes.',
        'temp_password_expired' => 'Ce mot de passe temporaire a expire. Demandez-en un nouveau.',
        'rate_limited' => 'Trop de tentatives. Reessayez dans quelques minutes.',
        final String other => other,
        _ => error.message,
      });
    } on ServerErrorException {
      return const SignInUnavailable('Le serveur est indisponible');
    } on NetworkException catch (error) {
      return SignInUnavailable(error.message);
    } on ApiException catch (error) {
      return SignInUnavailable(error.message);
    }
  }

  /// "07 •• •• 03 04" from the digits typed, the way the account name is shown.
  static String maskPhone(String digits) => regisse.maskPhone(digits);

  /// Re-proves the password at the auth service and keeps the fresh access token it returns (same session, fresh proof):
  /// the next sensitive call (wallet, staff, exports) carries it. Throws [AccountActionException] with a ready message.
  Future<void> stepUp(String password) => _action(() async {
        final body = await _service.stepUp(password: password);
        final access = body['access_token'];
        final refresh = await _tokenStore.readRefreshToken();
        if (access is! String || access.isEmpty || refresh == null) throw const AccountActionException(_unusable);
        await _tokenStore.save(token: access, refreshToken: refresh, username: await currentUsername() ?? '');
      });

  /// Ends the session: revoked on the server when reachable, always wiped
  /// here. Offline, the refresh token dies with the local copy anyway, and
  /// the last access token expires within the hour.
  ///
  /// Queued sales are intentionally preserved — see [TokenStore.clear].
  Future<void> signOut() {
    _signInPassword = null;
    return _keeper.signOut();
  }

  // --- Number change (platform auth service) ------------------------------

  /// Asks the team for a WhatsApp code on [newPhone]. The password proves
  /// the person: a phone left unlocked must not be enough to move the shop.
  /// Returns the masked new number.
  Future<String> requestNumberChange({required String newPhone, required String password}) => _action(() async {
        try {
          return await _service.requestPhoneChange(newPhone: newPhone, password: password);
        } on ClientErrorException catch (e) {
          throw AccountActionException(switch (e.detail) {
            'invalid_credentials' => 'Mot de passe incorrect.',
            'phone_taken' => 'Ce numéro a déjà un compte Fidelia.',
            'same_phone' => 'C\'est déjà le numéro de ce compte.',
            'staff_cannot_change_phone' => 'Les comptes de l\'équipe changent de numéro par un super administrateur.',
            'login_locked' => 'Trop d\'essais. Réessayez dans 15 minutes.',
            'rate_limited' => 'Trop de demandes aujourd\'hui. Réessayez demain.',
            final String other => other,
            _ => e.message,
          });
        }
      });

  /// Moves the account to the new number with the code the team sent there. Returns the masked new number.
  Future<String> confirmNumberChange(String code) => _action(() async {
        final Map<String, Object?> body;
        try {
          body = await _service.confirmPhoneChange(code: code);
        } on ClientErrorException catch (e) {
          throw AccountActionException(switch (e.detail) {
            'wrong_activation_code' => 'Code incorrect ou expiré.',
            'no_activation_code' => 'Aucun code en cours : refaites la demande.',
            'activation_locked' => 'Trop d\'essais : refaites la demande.',
            'phone_taken' => 'Ce numéro a déjà un compte Fidelia.',
            'product_unavailable' => 'Le service est momentanément indisponible. Réessayez dans quelques minutes avec le même code.',
            final String other => other,
            _ => e.message,
          });
        }
        final effective = body['effective_at'];
        if (body['status'] == 'scheduled' && effective is String) {
          // A security delay: the old number keeps working until then, nothing to renew yet.
          numberChangeScheduledFor = DateTime.tryParse(effective)?.toLocal();
          return body['phone_masked'] as String? ?? '';
        }
        numberChangeScheduledFor = null;
        // This session stays alive on the old number's token: renew it, which carries the new number.
        if (!await refresh()) throw const AccountActionException(_unusable);
        return await currentUsername() ?? '';
      });

  // --- Joining Fidelia (fidelia-BE app/api/onboarding.py) --------------------

  /// Files the request an agent follows up. The agent calls the number, so
  /// nothing proves it here. Returns the server's message.
  Future<String> filePartnerRequest({
    required String phone,
    required String contactName,
    required String shopName,
    required String category,
    required String commune,
    String? address,
    String? walletProvider,
    String? notes,
  }) =>
      _action(() async {
        final body = await _client.postJson(
          '/api/partner-requests',
          body: {
            'phone': phone,
            'contact_name': contactName,
            'shop_name': shopName,
            'category': category,
            'commune': commune,
            if (address != null && address.isNotEmpty) 'address': address,
            if (walletProvider != null) 'wallet_provider': walletProvider,
            if (notes != null && notes.isNotEmpty) 'notes': notes,
          },
          authenticated: false,
        );
        return body['message'] as String? ?? '';
      });

  Future<T> _action<T>(Future<T> Function() run) async {
    try {
      return await run();
    } on ClientErrorException catch (error) {
      throw AccountActionException(_detail(error));
    } on ServerErrorException {
      throw const AccountActionException('Le serveur est indisponible');
    } on ApiException catch (error) {
      throw AccountActionException(error.message);
    }
  }

  static String _detail(ClientErrorException error) =>
      error.detail is String ? error.detail as String : error.message;
}
