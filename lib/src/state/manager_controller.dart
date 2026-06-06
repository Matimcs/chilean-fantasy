import 'dart:math';

import 'package:flutter/foundation.dart';

import '../data/manager_repository.dart';
import '../domain/economy.dart';

/// Estado de la economía del manager (equipo, caja, patrimonio, holdings).
/// Las mutaciones recargan el estado desde Supabase (fuente de verdad).
class ManagerController extends ChangeNotifier {
  ManagerController({ManagerRepository? repo})
      : _repo = repo ?? ManagerRepository();

  final ManagerRepository _repo;

  ManagerState? state;
  bool loading = false;
  bool drafting = false;
  String? error;

  Future<void> load() async {
    loading = true;
    error = null;
    notifyListeners();
    try {
      state = await _repo.loadState();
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

  /// Arma y PERSISTE un 15 inicial (2 ARQ/5 DEF/5 MED/3 DEL) dentro del presupuesto,
  /// fichando vía buy_player. Solo corre si el equipo está vacío. Reemplaza al
  /// equipo aleatorio local: ahora el "random" queda guardado en Supabase.
  Future<void> draftIfEmpty() async {
    final st = state;
    if (drafting || st == null || st.holdings.isNotEmpty) return;
    drafting = true;
    notifyListeners();
    try {
      final all = await _repo.market(limit: 1000);
      final rng = Random();
      double remaining = st.team.cashUsd.toDouble();
      int slotsLeft = 15;
      final picks = <int>[];

      int priceOf(Map<String, dynamic> m) =>
          (m['current_price_usd'] as num?)?.toInt() ?? 0;

      void pickPos(String pos, int n) {
        final pool = all.where((m) => m['position'] == pos).toList()
          ..shuffle(rng);
        for (int i = 0; i < n && pool.isNotEmpty; i++) {
          final target = remaining / slotsLeft;
          final affordable =
              pool.where((m) => priceOf(m) <= remaining).toList();
          if (affordable.isEmpty) break;
          affordable.sort((a, b) => (priceOf(a) - target)
              .abs()
              .compareTo((priceOf(b) - target).abs()));
          final chosen = affordable[rng.nextInt(min(3, affordable.length))];
          picks.add((chosen['player_id'] as num).toInt());
          remaining -= priceOf(chosen);
          slotsLeft--;
          pool.remove(chosen);
        }
      }

      pickPos('POR', 2);
      pickPos('DEF', 5);
      pickPos('MED', 5);
      pickPos('DEL', 3);

      for (final pid in picks) {
        await _repo.buyPlayer(st.team.id, pid); // slot null = sin alinear aún
      }
      await load();
    } catch (e) {
      error = e.toString();
    } finally {
      drafting = false;
      notifyListeners();
    }
  }
}
