import 'package:flutter/foundation.dart';

@immutable
class Team {
  final String id;
  final String name;
  final String shortName;
  final String? logoUrl;

  const Team({
    required this.id,
    required this.name,
    required this.shortName,
    required this.logoUrl,
  });
}

enum PlayerPosition { arquero, defensa, volante, delantero }

@immutable
class Player {
  final String id;
  final String name;
  final Team team;
  final PlayerPosition position;
  final double price;        // en millones de USD (ej: 1.09 = $1.09M)
  final int points;
  final double? priceChange; // diferencia de precio vs jornada anterior (en millones); null si no hay dato
  final double? priceChange5; // variación de precio en las últimas 5 fechas (en millones); null si no hay dato
  /// Puntos por jornada. Índice 0 = jornada más reciente, índice 4 = la más antigua.
  /// Puede tener menos de 5 elementos si el jugador tiene pocas jornadas jugadas.
  final List<int> roundPoints;

  const Player({
    required this.id,
    required this.name,
    required this.team,
    required this.position,
    required this.price,
    required this.points,
    this.priceChange,
    this.priceChange5,
    this.roundPoints = const [],
  });
}

@immutable
class StandingRow {
  final Team team;
  final int played;
  final int wins;
  final int draws;
  final int losses;
  final int goalsFor;
  final int goalsAgainst;
  final int points;

  const StandingRow({
    required this.team,
    required this.played,
    required this.wins,
    required this.draws,
    required this.losses,
    required this.goalsFor,
    required this.goalsAgainst,
    required this.points,
  });

  int get goalDifference => goalsFor - goalsAgainst;
}

@immutable
class Fixture {
  final String id;
  final int round;
  final DateTime kickoff;
  final Team home;
  final Team away;
  final int? homeGoals;
  final int? awayGoals;

  const Fixture({
    required this.id,
    required this.round,
    required this.kickoff,
    required this.home,
    required this.away,
    required this.homeGoals,
    required this.awayGoals,
  });

  bool get isPlayed => homeGoals != null && awayGoals != null;
}

@immutable
class FantasyTeam {
  final String id;
  final String name;
  final int budget;
  final List<Player> picks;

  const FantasyTeam({
    required this.id,
    required this.name,
    required this.budget,
    required this.picks,
  });

  double get spent => picks.fold(0.0, (sum, p) => sum + p.price);
  double get remaining => budget - spent;
  int get totalPoints => picks.fold(0, (sum, p) => sum + p.points);
}

