import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../data/api_sports_repository.dart';
import '../data/backend_repository.dart';
import '../data/mock_repository.dart';
import '../state/fantasy_controller.dart';
import 'app_frame.dart';
import 'router.dart';
import 'theme.dart';

class ChileanFantasyApp extends StatelessWidget {
  const ChileanFantasyApp({super.key});

  @override
  Widget build(BuildContext context) {
    const apiKey = String.fromEnvironment('APISPORTS_KEY');
    const season = int.fromEnvironment('APISPORTS_SEASON', defaultValue: 2026);
    const leagueId = int.fromEnvironment('APISPORTS_LEAGUE_ID', defaultValue: 0);
    final officialEnabled = apiKey.trim().isNotEmpty;
    const backendUrl = String.fromEnvironment('BACKEND_URL');
    final backendEnabled = backendUrl.trim().isNotEmpty;

    return MultiProvider(
      providers: [
        Provider<FantasyRepository>(
          create: (_) {
            final mock = MockFantasyRepository();
            if (backendEnabled) {
              return BackendFantasyRepository(baseUrl: backendUrl);
            }
            if (!officialEnabled) return mock;
            final api = ApiSportsFantasyRepository(
              apiKey: apiKey,
              season: season,
              leagueId: leagueId == 0 ? null : leagueId,
            );
            return FallbackFantasyRepository(primary: api, fallback: mock);
          },
        ),
        ChangeNotifierProvider<FantasyController>(
          create: (ctx) => FantasyController(
            repository: ctx.read<FantasyRepository>(),
          )..loadInitial(),
        ),
      ],
      child: MaterialApp(
        debugShowCheckedModeBanner: false,
        title: 'Chilean Fantasy',
        theme: buildTheme(),
        builder: (context, child) => AppFrame(
          child: child ?? const SizedBox.shrink(),
        ),
        onGenerateRoute: AppRouter.onGenerateRoute,
        initialRoute: AppRoutes.landing,
      ),
    );
  }
}

