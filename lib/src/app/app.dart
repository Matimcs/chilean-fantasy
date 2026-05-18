import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'package:supabase_flutter/supabase_flutter.dart';

import '../data/api_sports_repository.dart';
import '../data/backend_repository.dart';
import '../data/mock_repository.dart';
import '../services/auth_service.dart';
import '../state/fantasy_controller.dart';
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
    const apiKey = String.fromEnvironment('APISPORTS_KEY');
    const season = int.fromEnvironment('APISPORTS_SEASON', defaultValue: 2026);
    const leagueId =
        int.fromEnvironment('APISPORTS_LEAGUE_ID', defaultValue: 0);
    final officialEnabled = apiKey.trim().isNotEmpty;
    const backendUrl = String.fromEnvironment('BACKEND_URL');
    final backendEnabled = backendUrl.trim().isNotEmpty;

    return MultiProvider(
      providers: [
        Provider<FantasyRepository>(
          create: (_) {
            if (backendEnabled) {
              return BackendFantasyRepository(baseUrl: backendUrl);
            }
            if (!officialEnabled) return MockFantasyRepository();
            final api = ApiSportsFantasyRepository(
              apiKey: apiKey,
              season: season,
              leagueId: leagueId == 0 ? null : leagueId,
            );
            return FallbackFantasyRepository(primary: api, fallback: MockFantasyRepository());
          },
        ),
        ChangeNotifierProvider<FantasyController>(
          create: (ctx) => FantasyController(
            repository: ctx.read<FantasyRepository>(),
          )..loadInitial(),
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
