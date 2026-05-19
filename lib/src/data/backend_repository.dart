import 'dart:convert';
import 'dart:math';

import 'package:http/http.dart' as http;

import '../domain/models.dart';
import 'mock_repository.dart';

class BackendFantasyRepository implements FantasyRepository {
  BackendFantasyRepository({
    required String baseUrl,
    http.Client? client,
  })  : _baseUrl = baseUrl.replaceAll(RegExp(r'/+$'), ''),
        _client = client ?? http.Client();

  final String _baseUrl;
  final http.Client _client;

  Uri _uri(String path, [Map<String, String>? q]) {
    return Uri.parse('$_baseUrl$path').replace(queryParameters: q);
  }

  static const _timeout = Duration(seconds: 20);

  @override
  Future<List<StandingRow>> getStandings() async {
    final res = await _client.get(_uri('/v1/data/standings/latest')).timeout(_timeout);
    if (res.statusCode < 200 || res.statusCode >= 300) {
      throw Exception('Backend error ${res.statusCode}');
    }
    final json = jsonDecode(res.body) as Map<String, dynamic>;
    final list = (json['standings'] as List<dynamic>? ?? const []).cast<dynamic>();

    return list.map((e) {
      final m = e as Map<String, dynamic>;
      final name = (m['name'] as String?) ?? 'Equipo';
      final logoUrl = m['logo_url'] as String?;
      final goals = (m['goals'] as String?) ?? '0:0';
      final parts = goals.split(':');
      final gf = parts.isNotEmpty ? int.tryParse(parts[0]) ?? 0 : 0;
      final ga = parts.length > 1 ? int.tryParse(parts[1]) ?? 0 : 0;

      final team = Team(
        id: name,
        name: name,
        shortName: _shortName(name),
        logoUrl: logoUrl,
      );

      return StandingRow(
        team: team,
        played: (m['played'] as num?)?.toInt() ?? 0,
        wins: (m['wins'] as num?)?.toInt() ?? 0,
        draws: (m['draws'] as num?)?.toInt() ?? 0,
        losses: (m['losses'] as num?)?.toInt() ?? 0,
        goalsFor: gf,
        goalsAgainst: ga,
        points: (m['points'] as num?)?.toInt() ?? 0,
      );
    }).toList()
      ..sort((a, b) => b.points.compareTo(a.points));
  }

  @override
  Future<List<Player>> getPlayers() async {
    final res = await _client.get(_uri('/v1/data/players/latest')).timeout(_timeout);
    if (res.statusCode < 200 || res.statusCode >= 300) {
      throw Exception('Backend error ${res.statusCode}');
    }
    final json = jsonDecode(res.body) as Map<String, dynamic>;
    final list = (json['players'] as List<dynamic>? ?? const []).cast<dynamic>();

    if (list.isEmpty) {
      throw Exception('Backend devolvió lista de jugadores vacía');
    }

    return list.map((e) {
      final m = e as Map<String, dynamic>;
      final teamMap = m['team'] as Map<String, dynamic>?;
      final teamName = (teamMap?['name'] as String?) ?? 'Equipo';
      final team = Team(
        id: (teamMap?['id'] as String?) ?? teamName,
        name: teamName,
        shortName: _shortName(teamName),
        logoUrl: teamMap?['logo_url'] as String?,
      );

      final pos = _posFromBackend(m['position_group'] as String?) ??
          _posFromBackend(m['position_detail'] as String?) ??
          PlayerPosition.volante;

      return Player(
        id: '${team.id}:${(m['name'] as String?) ?? 'p'}:${m['shirt_number'] ?? ''}',
        name: (m['name'] as String?) ?? 'Jugador',
        team: team,
        position: pos,
        price: _normalizePrice(m['price'] as num?),
        points: (m['points'] as num?)?.toInt() ?? 0,
      );
    }).toList();
  }

  @override
  Future<FantasyTeam> getMyTeam() async {
    final players = await getPlayers();
    final rng = Random();

    List<Player> pickN(PlayerPosition pos, int n) {
      final pool = players.where((p) => p.position == pos).toList()..shuffle(rng);
      return pool.take(n).toList();
    }

    final picks = <Player>[
      ...pickN(PlayerPosition.arquero, 2),
      ...pickN(PlayerPosition.defensa, 4),
      ...pickN(PlayerPosition.volante, 4),
      ...pickN(PlayerPosition.delantero, 4),
    ];

    return FantasyTeam(
      id: 'myteam-1',
      name: 'Mi Equipo',
      budget: 100,
      picks: picks,
    );
  }

  /// Convierte market_price_usd (ej: 3_790_000) a unidades fantasy (ej: 38).
  /// Escala: USD / 100.000, mínimo 2 (precio base = 200K), máximo 999.
  int _normalizePrice(num? usdValue) {
    if (usdValue == null || usdValue <= 0) return 2;
    final units = (usdValue / 100000).round();
    return units.clamp(2, 999);
  }

  PlayerPosition? _posFromBackend(String? s) {
    if (s == null) return null;
    final v = s.toLowerCase();
    if (v.contains('arq') || v.contains('arqu')) return PlayerPosition.arquero;
    if (v.contains('def')) return PlayerPosition.defensa;
    if (v.contains('vol') || v.contains('medio') || v.contains('medi')) {
      return PlayerPosition.volante;
    }
    if (v.contains('del') || v.contains('delan')) return PlayerPosition.delantero;
    return null;
  }

  String _shortName(String name) {
    final cleaned = name
        .replaceAll(RegExp(r'[^A-Za-zÁÉÍÓÚÜÑáéíóúüñ ]'), '')
        .trim();
    final parts = cleaned.split(RegExp(r'\s+')).where((p) => p.isNotEmpty).toList();
    if (parts.isEmpty) return 'EQ';
    if (parts.length == 1) {
      final p = parts.first.toUpperCase();
      return p.length <= 3 ? p : p.substring(0, 3);
    }
    return (parts.take(3).map((p) => p[0].toUpperCase()).join());
  }

  // Por ahora, seguimos con mock para el resto.
  final _fallback = MockFantasyRepository();

  @override
  Future<List<Fixture>> getFixtures() => _fallback.getFixtures();

  // getPlayers() y getMyTeam() vienen del backend
}

