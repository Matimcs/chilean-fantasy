// Modelos de economía del manager (respaldados por Supabase).
// Ver supabase/economy.sql para el esquema.

class ManagerTeam {
  final String id; // uuid
  final int cashUsd; // caja disponible
  final String formation; // ej. "4-4-2"
  final int? captainPlayerId;
  final int totalPoints;

  const ManagerTeam({
    required this.id,
    required this.cashUsd,
    required this.formation,
    required this.captainPlayerId,
    required this.totalPoints,
  });

  factory ManagerTeam.fromJson(Map<String, dynamic> m) => ManagerTeam(
        id: m['id'] as String,
        cashUsd: (m['cash_usd'] as num?)?.toInt() ?? 0,
        formation: (m['formation'] as String?) ?? '4-4-2',
        captainPlayerId: (m['captain_player_id'] as num?)?.toInt(),
        totalPoints: (m['total_points'] as num?)?.toInt() ?? 0,
      );

  ManagerTeam copyWith({
    int? cashUsd,
    String? formation,
    int? captainPlayerId,
    bool clearCaptain = false,
    int? totalPoints,
  }) =>
      ManagerTeam(
        id: id,
        cashUsd: cashUsd ?? this.cashUsd,
        formation: formation ?? this.formation,
        captainPlayerId:
            clearCaptain ? null : (captainPlayerId ?? this.captainPlayerId),
        totalPoints: totalPoints ?? this.totalPoints,
      );
}

/// Un jugador que el manager posee (squad_holding) enriquecido con su valor de mercado.
class Holding {
  final String id; // uuid del holding
  final int playerId;
  final int purchasePriceUsd;
  final int? purchasedRound;
  final int shieldExtraUsd;
  final String? slot; // 'GK0','DEF1',...,'FWD2','BN0'..'BN3' o null

  // Datos de mercado (player_market):
  final String? name;
  final String? position; // POR/DEF/MED/DEL
  final String? teamName;
  final int currentPriceUsd;
  final int totalPoints;
  final List<int> roundPoints; // últimas jornadas, más reciente primero

  const Holding({
    required this.id,
    required this.playerId,
    required this.purchasePriceUsd,
    required this.purchasedRound,
    required this.shieldExtraUsd,
    required this.slot,
    required this.name,
    required this.position,
    required this.teamName,
    required this.currentPriceUsd,
    required this.totalPoints,
    required this.roundPoints,
  });

  bool get isStarter => slot != null && !slot!.startsWith('BN');
  bool get isBench => slot != null && slot!.startsWith('BN');

  /// Plusvalía desde la compra (puede ser negativa).
  int get gainUsd => currentPriceUsd - purchasePriceUsd;

  factory Holding.fromRow(Map<String, dynamic> h, Map<String, dynamic>? market) =>
      Holding(
        id: h['id'] as String,
        playerId: (h['player_id'] as num).toInt(),
        purchasePriceUsd: (h['purchase_price_usd'] as num?)?.toInt() ?? 0,
        purchasedRound: (h['purchased_round'] as num?)?.toInt(),
        shieldExtraUsd: (h['shield_extra_usd'] as num?)?.toInt() ?? 0,
        slot: h['slot'] as String?,
        name: market?['name'] as String?,
        position: market?['position'] as String?,
        teamName: market?['team_name'] as String?,
        currentPriceUsd: (market?['current_price_usd'] as num?)?.toInt() ??
            ((h['purchase_price_usd'] as num?)?.toInt() ?? 0),
        totalPoints: (market?['total_points'] as num?)?.toInt() ?? 0,
        roundPoints: (market?['round_points'] as List?)
                ?.map((e) => (e as num).toInt())
                .toList() ??
            const [],
      );
}

/// Estado de economía calculado (caja + patrimonio).
class ManagerState {
  final ManagerTeam team;
  final List<Holding> holdings;

  const ManagerState({required this.team, required this.holdings});

  int get squadValueUsd =>
      holdings.fold(0, (s, h) => s + h.currentPriceUsd);

  /// Patrimonio total = caja + valor de mercado de tu plantel.
  int get patrimonioUsd => team.cashUsd + squadValueUsd;

  int get starterCount => holdings.where((h) => h.isStarter).length;
  int get benchCount => holdings.where((h) => h.isBench).length;
  int get squadSize => holdings.length;
}
