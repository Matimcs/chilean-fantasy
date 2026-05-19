import 'dart:convert';

import 'package:http/http.dart' as http;

import '../domain/models.dart';
import 'mock_repository.dart';

/// Repositorio basado en API-Football (API-Sports).
///
/// - Trae equipos (con logos) y jugadores desde una fuente externa.
/// - Para usarlo debes pasar `--dart-define=APISPORTS_KEY=TU_KEY`.
/// - Si no hay key, o falla la API, se recomienda usar fallback (Mock).
class ApiSportsFantasyRepository implements FantasyRepository {
  ApiSportsFantasyRepository({
    required String apiKey,
    int season = 2026,
    int? leagueId,
    http.Client? client,
  })  : _apiKey = apiKey,
        _season = season,
        _leagueId = leagueId,
        _client = client ?? http.Client();

  final String _apiKey;
  final int _season;
  final int? _leagueId;
  final http.Client _client;

  static const _base = 'https://v3.football.api-sports.io';

  Future<Map<String, dynamic>> _get(String path, Map<String, String> query) async {
    final uri = Uri.parse('$_base/$path').replace(queryParameters: query);
    final res = await _client.get(
      uri,
      headers: {
        // API-Sports header (también existe x-rapidapi-key en RapidAPI, pero este es el recomendado).
        'x-apisports-key': _apiKey,
      },
    );
    if (res.statusCode < 200 || res.statusCode >= 300) {
      throw Exception('API-Sports error ${res.statusCode}');
    }
    return jsonDecode(res.body) as Map<String, dynamic>;
  }

  Future<int> _resolveChileLeagueId() async {
    if (_leagueId != null) return _leagueId;

    // Buscar ligas por país para encontrar "Primera División".
    final data = await _get('leagues', {'country': 'Chile'});
    final resp = (data['response'] as List<dynamic>).cast<dynamic>();
    for (final item in resp) {
      final map = item as Map<String, dynamic>;
      final league = (map['league'] as Map<String, dynamic>);
      final name = (league['name'] as String?) ?? '';
      final type = (league['type'] as String?) ?? '';
      if (type.toLowerCase() == 'league' && name.toLowerCase().contains('primera')) {
        return (league['id'] as num).toInt();
      }
    }

    // Fallback: si no encontramos, forzamos error con mensaje claro.
    throw Exception('No se pudo resolver leagueId para Chile/Primera División.');
  }

  Team _teamFromApi(Map<String, dynamic> t) {
    final id = (t['id'] as num).toInt().toString();
    final name = (t['name'] as String?) ?? 'Equipo';
    final rawCode = (t['code'] as String?)?.trim();
    final fallback = name.replaceAll(RegExp(r'[^A-Za-zÁÉÍÓÚÜÑáéíóúüñ]'), '').toUpperCase();
    final code = (rawCode != null && rawCode.isNotEmpty)
        ? rawCode
        : (fallback.isEmpty ? 'EQP' : fallback.substring(0, fallback.length.clamp(1, 3)));
    final logo = t['logo'] as String?;
    return Team(id: id, name: name, shortName: code, logoUrl: logo);
  }

  PlayerPosition _posFromApi(String? p) {
    final v = (p ?? '').toLowerCase();
    if (v.contains('goal')) return PlayerPosition.arquero;
    if (v.contains('def')) return PlayerPosition.defensa;
    if (v.contains('mid')) return PlayerPosition.volante;
    if (v.contains('att') || v.contains('forw') || v.contains('str')) {
      return PlayerPosition.delantero;
    }
    return PlayerPosition.volante;
  }

  double _estimatePrice(int points) {
    // Precio “fantasy” inventado pero estable: 6..15 aprox.
    final p = 6 + (points / 8).round();
    return p.clamp(6, 15).toDouble();
  }

  int _estimatePoints(Map<String, dynamic> stats) {
    // Puntos aproximados (no “oficial fantasy”): goles/asis/tarjetas/minutos.
    final goals = ((stats['goals'] as Map<String, dynamic>?)?['total'] as num?)?.toInt() ?? 0;
    final assists = ((stats['goals'] as Map<String, dynamic>?)?['assists'] as num?)?.toInt() ?? 0;
    final minutes = ((stats['games'] as Map<String, dynamic>?)?['minutes'] as num?)?.toInt() ?? 0;
    final yellow = ((stats['cards'] as Map<String, dynamic>?)?['yellow'] as num?)?.toInt() ?? 0;
    final red = ((stats['cards'] as Map<String, dynamic>?)?['red'] as num?)?.toInt() ?? 0;
    return goals * 5 + assists * 3 + (minutes / 90).floor() - yellow - red * 3;
  }

  @override
  Future<List<StandingRow>> getStandings() async {
    final leagueId = await _resolveChileLeagueId();
    final data = await _get(
      'standings',
      {'league': '$leagueId', 'season': '$_season'},
    );

    final resp = (data['response'] as List<dynamic>).cast<dynamic>();
    if (resp.isEmpty) return const [];
    final league = (resp.first as Map<String, dynamic>)['league'] as Map<String, dynamic>;
    final standings = (league['standings'] as List<dynamic>).cast<dynamic>();
    if (standings.isEmpty) return const [];
    final table = (standings.first as List<dynamic>).cast<dynamic>();

    return table.map((row) {
      final r = row as Map<String, dynamic>;
      final team = _teamFromApi(r['team'] as Map<String, dynamic>);
      final all = (r['all'] as Map<String, dynamic>?) ?? const {};
      final goals = (all['goals'] as Map<String, dynamic>?) ?? const {};
      return StandingRow(
        team: team,
        played: (all['played'] as num?)?.toInt() ?? 0,
        wins: (all['win'] as num?)?.toInt() ?? 0,
        draws: (all['draw'] as num?)?.toInt() ?? 0,
        losses: (all['lose'] as num?)?.toInt() ?? 0,
        goalsFor: (goals['for'] as num?)?.toInt() ?? 0,
        goalsAgainst: (goals['against'] as num?)?.toInt() ?? 0,
        points: (r['points'] as num?)?.toInt() ?? 0,
      );
    }).toList();
  }

  @override
  Future<List<Fixture>> getFixtures() async {
    final leagueId = await _resolveChileLeagueId();
    final data = await _get(
      'fixtures',
      {'league': '$leagueId', 'season': '$_season', 'next': '15'},
    );
    final resp = (data['response'] as List<dynamic>).cast<dynamic>();
    return resp.map((item) {
      final m = item as Map<String, dynamic>;
      final fixture = (m['fixture'] as Map<String, dynamic>);
      final teams = (m['teams'] as Map<String, dynamic>);
      final goals = (m['goals'] as Map<String, dynamic>);

      final home = _teamFromApi(teams['home'] as Map<String, dynamic>);
      final away = _teamFromApi(teams['away'] as Map<String, dynamic>);

      final dt = DateTime.tryParse((fixture['date'] as String?) ?? '') ?? DateTime.now();
      final roundStr =
          ((m['league'] as Map<String, dynamic>)['round'] as String?) ?? 'Fecha 1';
      final round = int.tryParse(roundStr.replaceAll(RegExp(r'\\D+'), '')) ?? 1;

      final hg = (goals['home'] as num?)?.toInt();
      final ag = (goals['away'] as num?)?.toInt();

      return Fixture(
        id: ((fixture['id'] as num?)?.toInt() ?? 0).toString(),
        round: round,
        kickoff: dt.toLocal(),
        home: home,
        away: away,
        homeGoals: hg,
        awayGoals: ag,
      );
    }).toList();
  }

  @override
  Future<List<Player>> getPlayers() async {
    final leagueId = await _resolveChileLeagueId();

    // API paginada; por defecto traemos 1 página (es suficiente para UI inicial).
    final data = await _get(
      'players',
      {'league': '$leagueId', 'season': '$_season', 'page': '1'},
    );
    final resp = (data['response'] as List<dynamic>).cast<dynamic>();
    final players = <Player>[];

    for (final item in resp) {
      final m = item as Map<String, dynamic>;
      final p = (m['player'] as Map<String, dynamic>);
      final statsList = (m['statistics'] as List<dynamic>).cast<dynamic>();
      if (statsList.isEmpty) continue;
      final stats = statsList.first as Map<String, dynamic>;

      final team = _teamFromApi(stats['team'] as Map<String, dynamic>);
      final pos = _posFromApi((stats['games'] as Map<String, dynamic>?)?['position'] as String?);
      final points = _estimatePoints(stats);

      players.add(
        Player(
          id: ((p['id'] as num?)?.toInt() ?? 0).toString(),
          name: (p['name'] as String?) ?? 'Jugador',
          team: team,
          position: pos,
          price: _estimatePrice(points),
          points: points,
        ),
      );
    }

    return players;
  }

  @override
  Future<FantasyTeam> getMyTeam() async {
    final players = await getPlayers();
    final picks = players.take(5).toList();
    return FantasyTeam(
      id: 'myteam-1',
      name: 'Mi Equipo',
      budget: 100,
      picks: picks,
    );
  }
}

/// Wrapper: intenta el repositorio principal y, si falla, devuelve datos de
/// error obvios (nombre "ERROR") para que sea inmediatamente visible en la UI.
class FallbackFantasyRepository implements FantasyRepository {
  FallbackFantasyRepository({required this.primary, FantasyRepository? fallback})
      : fallback = fallback;

  final FantasyRepository primary;
  final FantasyRepository? fallback;

  static const _errorTeam = Team(
    id: 'error',
    name: 'ERROR',
    shortName: 'ERR',
    logoUrl: null,
  );

  static Player _errorPlayer(int index, PlayerPosition pos) => Player(
        id: 'error-$index',
        name: 'ERROR',
        team: _errorTeam,
        position: pos,
        price: 0.0,
        points: 0,
      );

  static List<Player> _errorPlayers() => [
        for (int i = 0; i < 2; i++) _errorPlayer(i, PlayerPosition.arquero),
        for (int i = 2; i < 7; i++) _errorPlayer(i, PlayerPosition.defensa),
        for (int i = 7; i < 12; i++) _errorPlayer(i, PlayerPosition.volante),
        for (int i = 12; i < 16; i++) _errorPlayer(i, PlayerPosition.delantero),
      ];

  @override
  Future<List<Fixture>> getFixtures() async {
    try {
      return await primary.getFixtures();
    } catch (_) {
      if (fallback != null) return fallback!.getFixtures();
      return const <Fixture>[];
    }
  }

  @override
  Future<FantasyTeam> getMyTeam() async {
    try {
      return await primary.getMyTeam();
    } catch (_) {
      return FantasyTeam(
        id: 'error',
        name: 'ERROR',
        budget: 0,
        picks: _errorPlayers().take(5).toList(),
      );
    }
  }

  @override
  Future<List<Player>> getPlayers() async {
    try {
      return await primary.getPlayers();
    } catch (_) {
      return _errorPlayers();
    }
  }

  @override
  Future<List<StandingRow>> getStandings() async {
    try {
      return await primary.getStandings();
    } catch (_) {
      if (fallback != null) return fallback!.getStandings();
      return const <StandingRow>[];
    }
  }
}

