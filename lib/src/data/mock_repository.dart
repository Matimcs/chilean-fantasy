import '../domain/models.dart';

abstract class FantasyRepository {
  Future<List<StandingRow>> getStandings();
  Future<List<Fixture>> getFixtures();
  Future<List<Player>> getPlayers();
  Future<FantasyTeam> getMyTeam();
}

class MockFantasyRepository implements FantasyRepository {
  MockFantasyRepository();

  late final List<Team> _teams = const [
    Team(id: 'colo', name: 'Colo-Colo', shortName: 'CC', logoUrl: null),
    Team(id: 'ucatolica', name: 'U. Católica', shortName: 'UC', logoUrl: null),
    Team(id: 'uchile', name: 'U. de Chile', shortName: 'UCH', logoUrl: null),
    Team(id: 'huachipato', name: 'Huachipato', shortName: 'HUA', logoUrl: null),
    Team(id: 'palestino', name: 'Palestino', shortName: 'PAL', logoUrl: null),
    Team(id: 'everton', name: 'Everton', shortName: 'EVE', logoUrl: null),
    Team(id: 'cobreloa', name: 'Cobreloa', shortName: 'COB', logoUrl: null),
    Team(id: 'nublense', name: 'Ñublense', shortName: 'NUB', logoUrl: null),
  ];

  Team _t(String id) => _teams.firstWhere((t) => t.id == id);

  @override
  Future<List<StandingRow>> getStandings() async {
    await Future<void>.delayed(const Duration(milliseconds: 250));
    return [
      StandingRow(
        team: _t('colo'),
        played: 5,
        wins: 4,
        draws: 1,
        losses: 0,
        goalsFor: 9,
        goalsAgainst: 3,
        points: 13,
      ),
      StandingRow(
        team: _t('uchile'),
        played: 5,
        wins: 3,
        draws: 1,
        losses: 1,
        goalsFor: 7,
        goalsAgainst: 4,
        points: 10,
      ),
      StandingRow(
        team: _t('ucatolica'),
        played: 5,
        wins: 3,
        draws: 0,
        losses: 2,
        goalsFor: 6,
        goalsAgainst: 5,
        points: 9,
      ),
      StandingRow(
        team: _t('palestino'),
        played: 5,
        wins: 2,
        draws: 2,
        losses: 1,
        goalsFor: 6,
        goalsAgainst: 5,
        points: 8,
      ),
      StandingRow(
        team: _t('huachipato'),
        played: 5,
        wins: 2,
        draws: 1,
        losses: 2,
        goalsFor: 5,
        goalsAgainst: 5,
        points: 7,
      ),
      StandingRow(
        team: _t('everton'),
        played: 5,
        wins: 2,
        draws: 0,
        losses: 3,
        goalsFor: 4,
        goalsAgainst: 6,
        points: 6,
      ),
      StandingRow(
        team: _t('nublense'),
        played: 5,
        wins: 1,
        draws: 2,
        losses: 2,
        goalsFor: 4,
        goalsAgainst: 6,
        points: 5,
      ),
      StandingRow(
        team: _t('cobreloa'),
        played: 5,
        wins: 1,
        draws: 1,
        losses: 3,
        goalsFor: 3,
        goalsAgainst: 7,
        points: 4,
      ),
    ];
  }

  @override
  Future<List<Fixture>> getFixtures() async {
    await Future<void>.delayed(const Duration(milliseconds: 250));
    final now = DateTime.now();
    final base = DateTime(now.year, now.month, now.day, 18);
    return [
      Fixture(
        id: 'r5-1',
        round: 5,
        kickoff: base.subtract(const Duration(days: 6)),
        home: _t('colo'),
        away: _t('palestino'),
        homeGoals: 2,
        awayGoals: 1,
      ),
      Fixture(
        id: 'r5-2',
        round: 5,
        kickoff: base.subtract(const Duration(days: 5)),
        home: _t('uchile'),
        away: _t('everton'),
        homeGoals: 1,
        awayGoals: 1,
      ),
      Fixture(
        id: 'r6-1',
        round: 6,
        kickoff: base.add(const Duration(days: 1)),
        home: _t('ucatolica'),
        away: _t('nublense'),
        homeGoals: null,
        awayGoals: null,
      ),
      Fixture(
        id: 'r6-2',
        round: 6,
        kickoff: base.add(const Duration(days: 2)),
        home: _t('huachipato'),
        away: _t('cobreloa'),
        homeGoals: null,
        awayGoals: null,
      ),
      Fixture(
        id: 'r6-3',
        round: 6,
        kickoff: base.add(const Duration(days: 3)),
        home: _t('palestino'),
        away: _t('uchile'),
        homeGoals: null,
        awayGoals: null,
      ),
      Fixture(
        id: 'r6-4',
        round: 6,
        kickoff: base.add(const Duration(days: 3, hours: 2)),
        home: _t('everton'),
        away: _t('colo'),
        homeGoals: null,
        awayGoals: null,
      ),
    ];
  }

  @override
  Future<List<Player>> getPlayers() async {
    await Future<void>.delayed(const Duration(milliseconds: 250));
    return [
      Player(
        id: 'p1',
        name: 'Brayan Cortés',
        team: _t('colo'),
        position: PlayerPosition.arquero,
        price: 10,
        points: 22,
        roundPoints: [3, 9, 2, 5, 3],
      ),
      Player(
        id: 'p2',
        name: 'Matías Zaldivia',
        team: _t('uchile'),
        position: PlayerPosition.defensa,
        price: 9,
        points: 18,
        roundPoints: [1, 4, 6, 3, 4],
      ),
      Player(
        id: 'p3',
        name: 'Gary Medel',
        team: _t('ucatolica'),
        position: PlayerPosition.defensa,
        price: 8,
        points: 15,
        roundPoints: [2, 1, 8, 2, 2],
      ),
      Player(
        id: 'p4',
        name: 'César Pinares',
        team: _t('ucatolica'),
        position: PlayerPosition.volante,
        price: 11,
        points: 24,
        roundPoints: [8, 3, 5, 4, 4],
      ),
      Player(
        id: 'p5',
        name: 'Leonardo Gil',
        team: _t('colo'),
        position: PlayerPosition.volante,
        price: 12,
        points: 27,
        roundPoints: [9, 5, 4, 5, 4],
      ),
      Player(
        id: 'p6',
        name: 'Luciano Pons',
        team: _t('uchile'),
        position: PlayerPosition.delantero,
        price: 13,
        points: 26,
        roundPoints: [10, 4, 3, 5, 4],
      ),
      Player(
        id: 'p7',
        name: 'Maximiliano Rodríguez',
        team: _t('huachipato'),
        position: PlayerPosition.delantero,
        price: 9,
        points: 16,
        roundPoints: [2, 3, 4, 3, 4],
      ),
      Player(
        id: 'p8',
        name: 'Misael Dávila',
        team: _t('everton'),
        position: PlayerPosition.volante,
        price: 9,
        points: 14,
        roundPoints: [1, 4, 2, 4, 3],
      ),
      Player(
        id: 'p9',
        name: 'Carlos Palacios',
        team: _t('colo'),
        position: PlayerPosition.delantero,
        price: 14,
        points: 30,
        roundPoints: [11, 5, 6, 4, 4],
      ),
      Player(
        id: 'p10',
        name: 'Jonathan Andía',
        team: _t('uchile'),
        position: PlayerPosition.defensa,
        price: 8,
        points: 12,
        roundPoints: [0, 3, 4, 2, 3],
      ),
      Player(
        id: 'p11',
        name: 'Nicolás Guerra',
        team: _t('uchile'),
        position: PlayerPosition.delantero,
        price: 10,
        points: 19,
        roundPoints: [5, 4, 3, 4, 3],
      ),
      Player(
        id: 'p12',
        name: 'Bryan Rabello',
        team: _t('palestino'),
        position: PlayerPosition.volante,
        price: 10,
        points: 17,
        roundPoints: [3, 5, 2, 4, 3],
      ),
      // Volante extra para cubrir formación 3-5-2
      Player(
        id: 'p16',
        name: 'Felipe Mora',
        team: _t('colo'),
        position: PlayerPosition.volante,
        price: 11,
        points: 20,
        roundPoints: [4, 5, 3, 4, 4],
      ),
      // Defensas extra para cubrir formación 4-3-3 / 5-3-2
      Player(
        id: 'p13',
        name: 'Benjamín Kuscevic',
        team: _t('colo'),
        position: PlayerPosition.defensa,
        price: 9,
        points: 13,
        roundPoints: [2, 3, 2, 3, 3],
      ),
      Player(
        id: 'p14',
        name: 'Emilio Amor',
        team: _t('colo'),
        position: PlayerPosition.defensa,
        price: 8,
        points: 10,
        roundPoints: [1, 2, 3, 2, 2],
      ),
      // Arquero adicional
      Player(
        id: 'p15',
        name: 'Sebastián Pérez',
        team: _t('nublense'),
        position: PlayerPosition.arquero,
        price: 7,
        points: 9,
        roundPoints: [1, 2, 1, 3, 2],
      ),
    ];
  }

  @override
  Future<FantasyTeam> getMyTeam() async {
    await Future<void>.delayed(const Duration(milliseconds: 250));
    final players = await getPlayers();
    final picks = <Player>[
      players.firstWhere((p) => p.id == 'p1'),
      players.firstWhere((p) => p.id == 'p2'),
      players.firstWhere((p) => p.id == 'p3'),
      players.firstWhere((p) => p.id == 'p5'),
      players.firstWhere((p) => p.id == 'p6'),
    ];

    return FantasyTeam(
      id: 'myteam-1',
      name: 'Mi Equipo',
      budget: 100,
      picks: picks,
    );
  }
}

