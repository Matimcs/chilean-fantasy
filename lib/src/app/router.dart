import 'package:flutter/material.dart';

import '../features/auth/login_screen.dart';
import '../features/auth/signup_screen.dart';
import '../features/landing/landing_screen.dart';
import '../features/leagues/add_league_screen.dart';
import '../features/leagues/league_home_screen.dart';
import '../features/shell/shell_screen.dart';
import '../features/players/player_detail_screen.dart';
import '../features/profile/profile_screen.dart';
import '../features/support/support_screen.dart';
import '../features/legal/legal_screen.dart';
import '../features/fixtures/fixtures_screen.dart';
import '../features/ideal11/ideal11_screen.dart';
import '../features/players/players_screen.dart';
import '../features/ranking/ranking_screen.dart';
import '../features/lesionados/lesionados_screen.dart';

class AppRoutes {
  static const landing = '/landing';
  static const login = '/login';
  static const signup = '/signup';
  static const shell = '/';
  static const profile = '/profile';
  static const support = '/support';
  static const legal = '/legal';
  static const addLeague = '/add-league';
  static const leagueHome = '/league-home';
  static const playerDetail = '/player';
  static const mercado = '/mercado';
  static const mi11 = '/mi11';
  static const ranking = '/ranking';
  static const calendario = '/calendario';
  static const lesionados = '/lesionados';
}

class ShellArgs {
  final int initialIndex;
  const ShellArgs({required this.initialIndex});
}

class AppRouter {
  static Route<dynamic> onGenerateRoute(RouteSettings settings) {
    switch (settings.name) {
      case AppRoutes.landing:
        return MaterialPageRoute<void>(
          settings: settings,
          builder: (_) => const LandingScreen(),
        );
      case AppRoutes.login:
        return MaterialPageRoute<void>(
          settings: settings,
          builder: (_) => const LoginScreen(),
        );
      case AppRoutes.signup:
        return MaterialPageRoute<void>(
          settings: settings,
          builder: (_) => const SignupScreen(),
        );
      case AppRoutes.profile:
        return MaterialPageRoute<void>(
          settings: settings,
          builder: (_) => const ProfileScreen(),
        );
      case AppRoutes.support:
        return MaterialPageRoute<void>(
          settings: settings,
          builder: (_) => const SupportScreen(),
        );
      case AppRoutes.legal:
        return MaterialPageRoute<void>(
          settings: settings,
          builder: (_) => const LegalScreen(),
        );
      case AppRoutes.addLeague:
        return MaterialPageRoute<void>(
          settings: settings,
          builder: (_) => const AddLeagueScreen(),
        );
      case AppRoutes.leagueHome:
        return MaterialPageRoute<void>(
          settings: settings,
          builder: (_) => const LeagueHomeScreen(),
        );
      case AppRoutes.shell:
        final args = settings.arguments;
        if (args is ShellArgs) {
          return MaterialPageRoute<void>(
            settings: settings,
            builder: (_) => ShellScreen(initialIndex: args.initialIndex),
          );
        }
        return MaterialPageRoute<void>(
          settings: settings,
          builder: (_) => const ShellScreen(),
        );
      case AppRoutes.mercado:
        return MaterialPageRoute<void>(
          settings: settings,
          builder: (_) => Scaffold(
            appBar: AppBar(title: const Text('Mercado')),
            body: const PlayersScreen(),
          ),
        );
      case AppRoutes.mi11:
        return MaterialPageRoute<void>(
          settings: settings,
          builder: (_) => Scaffold(
            appBar: AppBar(title: const Text('11 Ideal')),
            body: const Ideal11Screen(),
          ),
        );
      case AppRoutes.calendario:
        return MaterialPageRoute<void>(
          settings: settings,
          builder: (_) => Scaffold(
            appBar: AppBar(title: const Text('Calendario')),
            body: const FixturesScreen(),
          ),
        );
      case AppRoutes.ranking:
        return MaterialPageRoute<void>(
          settings: settings,
          builder: (_) => const RankingScreen(),
        );
      case AppRoutes.lesionados:
        return MaterialPageRoute<void>(
          settings: settings,
          builder: (_) => const LesionadosScreen(),
        );
      case AppRoutes.playerDetail:
        final args = settings.arguments;
        if (args is PlayerDetailArgs) {
          return MaterialPageRoute<void>(
            settings: settings,
            builder: (_) => PlayerDetailScreen(args: args),
          );
        }
        return _errorRoute(settings, 'Argumentos inválidos para PlayerDetail.');
      default:
        return _errorRoute(settings, 'Ruta no encontrada: ${settings.name}');
    }
  }

  static Route<dynamic> _errorRoute(RouteSettings settings, String message) {
    return MaterialPageRoute<void>(
      settings: settings,
      builder: (_) => Scaffold(
        appBar: AppBar(title: const Text('Error')),
        body: Center(
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Text(message, textAlign: TextAlign.center),
          ),
        ),
      ),
    );
  }
}
