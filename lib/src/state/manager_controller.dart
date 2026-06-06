import 'package:flutter/foundation.dart';

import '../data/manager_repository.dart';
import '../domain/economy.dart';

/// Estado de la economía del manager (equipo, caja, patrimonio, holdings).
/// Las mutaciones recargan el estado desde Supabase (fuente de verdad).
class ManagerController extends ChangeNotifier {
  ManagerController({ManagerRepository? repo})
      : _repo = repo ?? ManagerRepository();

  final ManagerRepository _repo;

  String? leagueId; // liga activa (null = modo global/legacy)
  ManagerState? state;
  bool loading = false;
  bool drafting = false;
  String? error;

  /// Cambia la liga activa y recarga equipo + mercado de esa liga.
  Future<void> setLeague(String? id) async {
    if (leagueId == id && state != null) return;
    leagueId = id;
    state = null;
    dailyMarketList = null;
    error = null;
    await load();
    await loadDailyMarket();
  }

  List<Map<String, dynamic>>? dailyMarketList; // tienda de la liga (12 del día)
  bool marketLoading = false;

  Future<void> loadDailyMarket() async {
    if (marketLoading) return;
    marketLoading = true;
    notifyListeners();
    try {
      dailyMarketList = await _repo.dailyMarket(leagueId: leagueId);
    } catch (e) {
      error = e.toString();
    } finally {
      marketLoading = false;
      notifyListeners();
    }
  }

  Future<void> load() async {
    loading = true;
    error = null;
    notifyListeners();
    try {
      state = await _repo.loadState(leagueId: leagueId);
    } catch (e) {
      error = e.toString();
    } finally {
      loading = false;
      notifyListeners();
    }
  }

  Future<void> _mutate(Future<void> Function() op) async {
    try {
      await op();
      await load();
    } catch (e) {
      error = e.toString();
      notifyListeners();
      rethrow; // la pantalla puede mostrar un SnackBar con el mensaje
    }
  }

  Future<void> buy(int playerId, {String? slot}) async {
    final m = state?.team;
    if (m == null) return;
    await _mutate(() => _repo.buyPlayer(m.id, playerId, slot: slot));
  }

  Future<void> sell(String holdingId) =>
      _mutate(() => _repo.sellPlayer(holdingId));

  Future<void> setSlot(String holdingId, String? slot) =>
      _mutate(() => _repo.setSlot(holdingId, slot));

  Future<void> setFormation(String formation) {
    final m = state?.team;
    if (m == null) return Future.value();
    return _mutate(() => _repo.setFormation(m.id, formation));
  }

  Future<void> setCaptain(int? captainPlayerId) {
    final m = state?.team;
    if (m == null) return Future.value();
    return _mutate(() => _repo.setCaptain(m.id, captainPlayerId));
  }

  Future<List<Map<String, dynamic>>> market(
          {String? positionFilter, int limit = 100}) =>
      _repo.market(positionFilter: positionFilter, limit: limit);

  /// Arma el 15 inicial. La selección + presupuesto se resuelven 100% en el
  /// servidor (función draft_team): anti-cheat. Solo corre si el equipo está vacío.
  Future<void> draftIfEmpty() async {
    final st = state;
    if (drafting || st == null || st.holdings.isNotEmpty) return;
    drafting = true;
    notifyListeners();
    try {
      await _repo.draftTeam(st.team.id);
      await load();
    } catch (e) {
      error = e.toString();
    } finally {
      drafting = false;
      notifyListeners();
    }
  }
}
