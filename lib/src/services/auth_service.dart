import 'package:supabase_flutter/supabase_flutter.dart';

/// Wrapper sobre Supabase Auth.
/// Accede vía `AuthService.instance` o directamente con `supabase.auth`.
class AuthService {
  AuthService._();
  static final AuthService instance = AuthService._();

  SupabaseClient get _client => Supabase.instance.client;

  // ── Estado ───────────────────────────────────────────────────────────────

  User? get currentUser => _client.auth.currentUser;
  bool get isLoggedIn => currentUser != null;

  /// Stream de cambios de sesión (signIn, signOut, tokenRefresh, etc.)
  Stream<AuthState> get authStateChanges => _client.auth.onAuthStateChange;

  /// JWT actual (para enviar al backend como Bearer token)
  String? get accessToken => _client.auth.currentSession?.accessToken;

  // ── Email + contraseña ───────────────────────────────────────────────────

  Future<AuthResponse> signUp({
    required String email,
    required String password,
  }) =>
      _client.auth.signUp(email: email, password: password);

  Future<AuthResponse> signIn({
    required String email,
    required String password,
  }) =>
      _client.auth.signInWithPassword(email: email, password: password);

  // ── Google OAuth ─────────────────────────────────────────────────────────

  /// Abre el browser para login con Google.
  /// En móvil redirige vía deep link; en Windows usa localhost.
  Future<bool> signInWithGoogle() {
    // En desktop (Windows/macOS/Linux) supabase_flutter escucha en localhost
    // automáticamente. En mobile usamos el deep link.
    const isDesktop = bool.fromEnvironment('dart.library.io') &&
        !bool.fromEnvironment('dart.library.html');
    return _client.auth.signInWithOAuth(
      OAuthProvider.google,
      redirectTo: isDesktop ? null : 'io.chileanfantasy://login-callback',
    );
  }

  // ── Cerrar sesión ────────────────────────────────────────────────────────

  Future<void> signOut() => _client.auth.signOut();
}
