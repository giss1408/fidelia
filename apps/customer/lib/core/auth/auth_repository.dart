import 'package:regisse_auth/regisse_auth.dart' hide maskPhone;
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

/// Wrong password or code, a locked or suspended number. Distinct from
/// [SignInUnavailable] so the UI can say why instead of "no connection".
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

/// The number already has an account without a password (from SMS sign-in,
/// or created by the team). The team sends a code on WhatsApp; [message] says
/// so, and [AuthRepository.claim] sets the password with it.
class SignInNeedsClaim extends SignInResult {
  const SignInNeedsClaim(this.message);
  final String message;
}

/// Sign-in with phone number + password, session renewal, sign-out, all at the platform auth service (SSO).
///
/// The auth service issues a short-lived access token and a single-use refresh token; both live in [TokenStore]. An expired access
/// token is renewed with [refresh] before or after the request that needs it (see `providers.dart`). Fidelia only receives the access
/// token it was issued, and records nothing until the account is activated.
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

  late final AuthClient _service;
  late final SessionKeeper _keeper;

  /// Set by [confirmNumberChange] in auth mode: when the change takes effect if the service applies a security delay (24 h), else null.
  DateTime? numberChangeScheduledFor;

  static const _product = 'fidelia';

  /// The temporary password just typed, in memory only, so the forced "new password" step can send it as the current one.
  String? _signInPassword;

  /// Shown after sign-up in auth mode: the account waits for the code a Fidelia admin sends on WhatsApp.
  static const activationPending =
      'Compte créé. L\'équipe Fidelia vous envoie un code sur WhatsApp : saisissez-le ici pour activer votre compte.';

  /// The session this app opens.
  /// Anyone with a number gets one.
  static const appRole = 'customer';

  final ApiClient _client;
  final TokenStore _tokenStore;

  /// Whether this device holds a session: a live access token, or a refresh
  /// token that can mint one. The server stays the authority; a refused
  /// refresh clears the session.
  Future<bool> hasValidSession() => _keeper.hasValidSession();

  Future<String?> currentUsername() => _tokenStore.readUsername();

  static const _unusable = 'La réponse du serveur est inutilisable';
  static const noPasswordYet = 'Ce numéro n\'a pas encore de mot de passe. Créez votre compte avec ce numéro.';

  /// Exchanges the number and password for a session.
  Future<SignInResult> signIn({required String phone, required String password}) => _authSignIn(phone, password);

  /// Creates the pending account at auth: no session, the code is sent on WhatsApp. Answers [SignInNeedsClaim] to say so.
  Future<SignInResult> register({required String phone, required String password, String? loyaltyConsentVersion}) =>
      _authRegister(phone, password);

  /// Activates the account with the code sent on WhatsApp, signs in with the password chosen at sign-up and records the loyalty
  /// consent in fidelia.
  Future<SignInResult> claim({
    required String phone,
    required String code,
    required String password,
    String? loyaltyConsentVersion,
  }) =>
      _authActivate(phone, code, password, loyaltyConsentVersion);

  /// Asks the team for a temporary password, sent on WhatsApp to [phone].
  /// Returns the server's answer, which never says whether the number has an
  /// account.
  Future<String> requestPassword(String phone) => _action(() async {
        final body = await _service.requestPasswordReset(phone);
        return body['message'] as String? ?? 'Si ce numéro a un compte, l\'équipe Fidelia vous envoie un mot de passe temporaire sur WhatsApp.';
      });

  /// Sets a new password. [current] is omitted right after signing in with a
  /// temporary password. The server's new token pair replaces the stored
  /// one, which no longer carries the `pc` claim.
  Future<void> changePassword({String? current, required String newPassword}) => _action(() async {
        final currentPassword = current ?? _signInPassword;
        if (currentPassword == null) throw const AccountActionException('Saisissez votre mot de passe actuel.');
        try {
          await _service.changePassword(current: currentPassword, next: newPassword);
        } on ClientErrorException catch (e) {
          throw AccountActionException(e.detail == 'invalid_credentials' ? 'Mot de passe actuel incorrect.' : _detail(e));
        }
        _signInPassword = null;
        // The change itself returns no token: renew, which issues one without the "must change" mark.
        if (!await refresh()) throw const AccountActionException(_unusable);
      });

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
      return SignInRejected(_authMessage(error));
    } on ServerErrorException {
      return const SignInUnavailable('Le serveur est indisponible');
    } on NetworkException catch (error) {
      return SignInUnavailable(error.message);
    } on ApiException catch (error) {
      return SignInUnavailable(error.message);
    }
  }

  /// Sign-up at auth: no session yet. The account waits for the code a Fidelia admin sends on WhatsApp (see [claim]).
  Future<SignInResult> _authRegister(String phone, String password) async {
    try {
      await _service.register(phone: phone, password: password);
      return const SignInNeedsClaim(activationPending);
    } on ClientErrorException catch (error) {
      return SignInRejected(_authMessage(error));
    } on ServerErrorException {
      return const SignInUnavailable('Le serveur est indisponible');
    } on NetworkException catch (error) {
      return SignInUnavailable(error.message);
    } on ApiException catch (error) {
      return SignInUnavailable(error.message);
    }
  }

  /// Activates with the WhatsApp code, signs in with the password chosen at sign-up, and records the loyalty consent ticked at
  /// sign-up (a fidelia setting, kept in fidelia).
  Future<SignInResult> _authActivate(String phone, String code, String password, String? loyaltyConsentVersion) async {
    try {
      await _service.activate(phone: phone, code: code);
    } on ClientErrorException catch (error) {
      return SignInRejected(_authMessage(error));
    } on ServerErrorException {
      return const SignInUnavailable('Le serveur est indisponible');
    } on NetworkException catch (error) {
      return SignInUnavailable(error.message);
    } on ApiException catch (error) {
      return SignInUnavailable(error.message);
    }
    final result = await _authSignIn(phone, password);
    if (result is SignInSuccess && loyaltyConsentVersion != null) {
      try {
        await _client.postJson('/api/customer/loyalty-consent', body: {'version': loyaltyConsentVersion});
      } on ApiException {
        // Not fatal: the switch in the account screen offers it again.
      }
    }
    return result;
  }

  static String _authMessage(ClientErrorException error) => switch (error.detail) {
        'invalid_credentials' => 'Numéro ou mot de passe incorrect.',
        'not_activated' => 'Ce compte n\'est pas encore activé : saisissez le code envoyé par l\'équipe Fidelia sur WhatsApp.',
        'account_blocked' => 'Ce compte est suspendu. Contactez Fidelia.',
        'no_access_to_app' => 'Ce numéro n\'a pas accès à cette application.',
        'login_locked' => 'Trop d\'essais. Réessayez dans 15 minutes.',
        'temp_password_expired' => 'Ce mot de passe temporaire a expiré. Demandez-en un nouveau.',
        'rate_limited' => 'Trop de tentatives. Réessayez dans quelques minutes.',
        'phone_taken' => 'Ce numéro a déjà un compte : connectez-vous, ou demandez un nouveau mot de passe.',
        'wrong_activation_code' => 'Code incorrect ou expiré.',
        'weak_password' => 'Mot de passe trop simple : choisissez-en un autre.',
        final String other => other,
        _ => error.message,
      };

  /// "07 •• •• 03 04" from the digits typed, the way the account name is shown.
  static String maskPhone(String digits) => regisse.maskPhone(digits);

  /// Renews the access token. True when a new one is stored; false when the
  /// server refused the refresh token (the session is over). Throws
  /// [NetworkException] or [ServerErrorException] when the server could not
  /// say, so being offline never signs anyone out.
  Future<bool> refresh() => _keeper.refresh();

  /// Ends the session: revoked on the server when reachable, always wiped
  /// here. Offline, the refresh token dies with the local copy anyway, and
  /// the last access token expires within the hour.
  Future<void> signOut() {
    _signInPassword = null;
    return _keeper.signOut();
  }

  // --- Number change (platform auth service) ------------------------------

  /// Asks the team for a WhatsApp code on [newPhone]. The password proves
  /// the person: a phone left unlocked must not be enough to move the
  /// account. Returns the masked new number.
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

  /// Moves the account to the new number with the code the team sent there.
  /// The server ends every other session and returns a new one for this
  /// device, stored here. Returns the masked new number.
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
