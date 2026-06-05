import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'package:supabase_flutter/supabase_flutter.dart';

import '../data/api_sports_repository.dart' show FallbackFantasyRepository;
import '../data/backend_repository.dart';
import '../data/mock_repository.dart' show FantasyRepository;
import '../services/auth_service.dart';
import '../state/fantasy_controller.dart';
import '../state/manager_controller.dart';
import 'app_frame.dart';
import 'router.dart';
import 'theme.dart';

class ChileanFantasyApp extends StatefulWidget {
  const ChileanFantasyApp({super.key});

  @override
  State<ChileanFantasyApp> createState() => _ChileanFantasyAppState();
}

class _ChileanFantasyAppState extends State<ChileanFantasyApp> {
  final _navigatorKey = GlobalKey<NavigatorState>();

  @override
  void initState() {
    super.initState();
    // Escuchar cambios de sesión (login por Google OAuth, logout, etc.)
    AuthService.instance.authStateChanges.listen((data) {
      final event = data.event;
      final nav = _navigatorKey.currentState;
      if (nav == null) return;

      if (event == AuthChangeEvent.signedIn) {
        nav.pushNamedAndRemoveUntil(AppRoutes.shell, (_) => false);
      } else if (event == AuthChangeEvent.signedOut) {
        nav.pushNamedAndRemoveUntil(AppRoutes.landing, (_) => false);
      }
    });
  }

  @override
  Widget build(BuildContext context) {
    // URL del backend (Render). run_windows.bat pasa el valor real vía --dart-define.
    // El defaultValue funciona como fallback para runs directos desde VS Code.
    // FallbackFantasyRepository captura errores de red y cae a mock.
    const backendUrl = String.fromEnvironment(
      'BACKEND_URL',
      defaultValue: 'https://chilean-fantasy.onrender.com',
    );

    return MultiProvider(
      providers: [
        Provider<FantasyRepository>(
          create: (_) {
            // Siempre intenta el backend (localhost o URL explícita).
            // Si falla (no corre el servidor), cae automáticamente a mock.
            return FallbackFantasyRepository(
              primary: BackendFantasyRepository(baseUrl: backendUrl),
            );
          },
        ),
        ChangeNotifierProvider<FantasyController>(
          create: (ctx) => FantasyController(
            repository: ctx.read<FantasyRepository>(),
          )..loadInitial(),
        ),
        // Economía del manager (Supabase): equipo, caja, patrimonio, fichajes.
        ChangeNotifierProvider<ManagerController>(
          create: (_) => ManagerController(),
        ),
      ],
      child: MaterialApp(
        navigatorKey: _navigatorKey,
        debugShowCheckedModeBanner: false,
        title: 'Chilean Fantasy',
        theme: buildTheme(),
        builder: (context, child) => AppFrame(
          child: child ?? const SizedBox.shrink(),
        ),
        onGenerateRoute: AppRouter.onGenerateRoute,
        // Si ya hay sesión activa → ir directo al shell; si no → landing
        initialRoute: AuthService.instance.isLoggedIn
            ? AppRoutes.shell
            : AppRoutes.landing,
      ),
    );
  }
}
