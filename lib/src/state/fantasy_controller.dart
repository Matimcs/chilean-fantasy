import 'package:flutter/foundation.dart';
import 'dart:math';

import '../data/mock_repository.dart';
import '../domain/models.dart';

class FantasyController extends ChangeNotifier {
  FantasyController({required FantasyRepository repository})
      : _repository = repository;

  final FantasyRepository _repository;

  bool isLoading = false;
  String? errorMessage;

  List<StandingRow> standings = const [];
  List<Fixture> fixtures = const [];
  List<Player> players = const [];
  List<Player> marketPlayers = const [];
  FantasyTeam? myTeam;

  Future<void> loadInitial() async {
    isLoading = true;
    errorMessage = null;
    notifyListeners();

    try {
      final results = await Future.wait([
        _repository.getStandings(),
        _repository.getFixtures(),
        _repository.getPlayers(),
        _repository.getMyTeam(),
      ]);
      standings = results[0] as List<StandingRow>;
      fixtures = results[1] as List<Fixture>;
      players = results[2] as List<Player>;
      myTeam = results[3] as FantasyTeam;

      marketPlayers = _buildMarketPool(players);
    } catch (e) {
      errorMessage = 'No se pudo cargar la información.';
    } finally {
      isLoading = false;
      notifyListeners();
    }
  }

  List<Player> _buildMarketPool(List<Player> all) {
    final rng = Random();
    List<Player> pick(PlayerPosition pos, int n) {
      final pool = all.where((p) => p.position == pos).toList()..shuffle(rng);
      return pool.take(n).toList();
    }

    return <Player>[
      ...pick(PlayerPosition.arquero, 3), // POR
      ...pick(PlayerPosition.defensa, 4),
      ...pick(PlayerPosition.volante, 4), // MED
      ...pick(PlayerPosition.delantero, 4),
    ];
  }

  bool isPicked(Player p) => (myTeam?.picks.any((x) => x.id == p.id) ?? false);

  int get budget => myTeam?.budget ?? 100;
  double get spent => myTeam?.spent ?? 0.0;
  double get remaining => myTeam?.remaining ?? (budget - spent);
  int get myPoints => myTeam?.totalPoints ?? 0;

  static const int maxSquadSize = 14; // 2 ARQ + 4 DEF + 4 VOL + 4 DEL (testing)

  bool canPick(Player p) {
    final team = myTeam;
    if (team == null) return false;
    if (isPicked(p)) return true;
    if (team.picks.length >= maxSquadSize) return false;
    if (team.spent + p.price > team.budget) return false;
    return true;
  }

  void togglePick(Player p) {
    final team = myTeam;
    if (team == null) return;

    final picks = List<Player>.from(team.picks);
    final idx = picks.indexWhere((x) => x.id == p.id);
    if (idx >= 0) {
      picks.removeAt(idx);
    } else {
      if (!canPick(p)) return;
      picks.add(p);
    }

    myTeam = FantasyTeam(
      id: team.id,
      name: team.name,
      budget: team.budget,
      picks: picks,
    );
    notifyListeners();
  }

  List<int> get rounds =>
      fixtures.map((f) => f.round).toSet().toList()..sort();

  List<Fixture> fixturesForRound(int round) {
    final filtered = fixtures.where((f) => f.round == round).toList();
    filtered.sort((a, b) => a.kickoff.compareTo(b.kickoff));
    return filtered;
  }
}

