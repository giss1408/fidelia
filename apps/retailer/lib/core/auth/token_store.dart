import 'package:regisse_auth/regisse_auth.dart' as shared;

// The token store and what a token says about itself live in `regisse_auth`, shared with every app that signs in at the platform.
export 'package:regisse_auth/regisse_auth.dart' show TokenStore, isTokenExpired, jwtExpiry, jwtMustChangePassword;

/// The session's role: "merchant" for the shop owner, "cashier" for staff the owner added. It only decides what the app shows; the
/// server refuses an owner-only request from a cashier anyway. Tokens from before cashiers existed carry "merchant" or nothing.
String jwtRole(String token) => shared.jwtRole(token, fallback: 'merchant');
