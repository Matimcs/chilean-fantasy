import 'package:flutter/material.dart';

import '../features/auth/login_screen.dart';
import '../features/auth/signup_screen.dart';
import '../features/landing/landing_screen.dart';
import '../features/leagues/add_league_screen.dart';
import '../features/leagues/league_home_screen.dart';
import '../features/shell/shell_screen.dart';
import '../features/players/player_detail_screen.dart';

class AppRoutes {
  static const landing = '/landing';
  static const login = '/login';
  static const signup = '/signup';
  static const addLeague = '/add-league';
  static const leagueHome = '/league-home';
  static const shell = '/';
  static const playerDetail = '/player';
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
