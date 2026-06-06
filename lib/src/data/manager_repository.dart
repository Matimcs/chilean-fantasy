import 'package:supabase_flutter/supabase_flutter.dart';

import '../domain/economy.dart';

/// Acceso a la economía del manager en Supabase.
/// Esquema y reglas: supabase/economy.sql
class ManagerRepository {
  SupabaseClient get _c => Supabase.instance.client;

  String get _uid {
    final u = _c.auth.currentUser;
    if (u == null) throw StateError('No hay sesión iniciada');
    return u.id;
  }

  /// Devuelve el equipo del usuario; lo crea (caja $12M automática) si no existe.
  Future<ManagerTeam> getOrCreateTeam({String? leagueId}) async {
    final q = _c.from('manager_team').select().eq('user_id', _uid);
    final existing = await (leagueId != null
            ? q.eq('league_id', leagueId)
            : q.isFilter('league_id', null))
        .maybeSingle();
    if (existing != null) return ManagerTeam.fromJson(existing);

    final created = await _c
        .from('manager_team')
        .insert({'user_id': _uid, if (leagueId != null) 'league_id': leagueId})
        .select()
        .single();
    return ManagerTeam.fromJson(created);
  }

  /// Holdings del manager + datos de mercado (join en cliente, sin FK).
  Future<List<Holding>> getHoldings(String managerId) async {
    final hs = await _c
        .from('squad_holding')
        .select()
        .eq('manager_team_id', managerId);
    final ids = hs.map<int>((h) => (h['player_id'] as num).toInt()).toList();
    final market = <int, Map<String, dynamic>>{};
    if (ids.isNotEmpty) {
      final rows = await _c
          .from('player_market')
          .select(
              'player_id,name,position,team_name,current_price_usd,total_points,round_points')
          .inFilter('player_id', ids);
      for (final r in rows) {
        market[(r['player_id'] as num).toInt()] = r;
      }
    }
    return hs
        .map<Holding>((h) =>
            Holding.fromRow(h, market[(h['player_id'] as num).toInt()]))
        .toList();
  }

  /// Estado completo (equipo + holdings) en una llamada.
  Future<ManagerState> loadState({String? leagueId}) async {
    final team = await getOrCreateTeam(leagueId: leagueId);
    final holdings = await getHoldings(team.id);
    return ManagerState(team: team, holdings: holdings);
  }

  // ── Mercado ────────────────────────────────────────────────────────────────
  /// Comprar a valor de mercado (la función valida saldo/plantel/duplicado).
  Future<void> buyPlayer(String managerId, int playerId, {String? slot}) =>
      _c.rpc('buy_player', params: {
        'p_manager': managerId,
        'p_player': playerId,
        'p_slot': slot,
      });

  /// Vender (plusvalía completa o regla 50% según economy_config).
  Future<void> sellPlayer(String holdingId) =>
      _c.rpc('sell_player', params: {'p_holding': holdingId});

  /// Draft inicial 100% server-side: el servidor elige y persiste los 15.
  Future<void> draftTeam(String managerId) =>
      _c.rpc('draft_team', params: {'p_manager': managerId});

  /// Mercado diario rotativo: 12 jugadores heterogéneos (posición + precio),
  /// estables por día (mismos para todos), elegidos en el servidor.
  Future<List<Map<String, dynamic>>> dailyMarket({String? leagueId}) async {
    final today = DateTime.now().toIso8601String().substring(0, 10); // yyyy-MM-dd
    final rows = await _c.rpc('daily_market', params: {
      'p_date': today,
      if (leagueId != null) 'p_league': leagueId,
    });
    return (rows as List).cast<Map<String, dynamic>>();
  }

  // ── Ligas ────────────────────────────────────────────────────────────────
  Future<Map<String, dynamic>> createLeague(String name) async {
    final r = await _c.rpc('create_league', params: {'p_name': name});
    return (r is List ? r.first : r) as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> joinLeague(String code) async {
    final r = await _c.rpc('join_league', params: {'p_code': code});
    return (r is List ? r.first : r) as Map<String, dynamic>;
  }

  Future<List<Map<String, dynamic>>> myLeagues() async {
    final rows = await _c.rpc('my_leagues');
    return (rows as List).cast<Map<String, dynamic>>();
  }

  // ── Alineación (edición directa permitida por RLS) ───────────────────────────
  Future<void> setSlot(String holdingId, String? slot) =>
      _c.from('squad_holding').update({'slot': slot}).eq('id', holdingId);

  Future<void> setFormation(String managerId, String formation) =>
      _c.from('manager_team').update({'formation': formation}).eq('id', managerId);

  Future<void> setCaptain(String managerId, int? captainPlayerId) =>
      _c.from('manager_team').update({
        'captain_player_id': captainPlayerId,
      }).eq('id', managerId);

  // ── Mercado disponible (catálogo para fichar) ────────────────────────────────
  /// Lista del mercado desde Supabase (player_market). Útil para la tienda.
  /// `excludePlayerIds`: ocultar los que ya tienes.
  Future<List<Map<String, dynamic>>> market({
    String? positionFilter, // POR/DEF/MED/DEL
    int limit = 100,
  }) async {
    var q = _c.from('player_market').select(
        'player_id,name,position,team_name,current_price_usd,last_round');
    if (positionFilter != null) q = q.eq('position', positionFilter);
    final rows = await q
        .order('current_price_usd', ascending: false)
        .limit(limit);
    return rows.cast<Map<String, dynamic>>();
  }
}
