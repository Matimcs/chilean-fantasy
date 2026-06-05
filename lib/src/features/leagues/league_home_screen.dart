import 'dart:math';
import 'dart:ui';

import 'package:flutter/material.dart';
import 'package:intl/intl.dart';
import 'package:provider/provider.dart';

import '../../app/router.dart';
import '../../design/tokens.dart';
import '../../domain/models.dart';
import '../../services/auth_service.dart';
import '../../state/fantasy_controller.dart';
import '../../widgets/team_crest.dart';

// ─────────────────────────────────────────────────────────────────────────────
// Args
// ─────────────────────────────────────────────────────────────────────────────

class LeagueHomeArgs {
  final String leagueName;
  const LeagueHomeArgs({required this.leagueName});
}

// ─────────────────────────────────────────────────────────────────────────────
// Presupuesto inicial (fácil de cambiar)
// ─────────────────────────────────────────────────────────────────────────────

const double _kBudget = 12.0; // $12M

// ─────────────────────────────────────────────────────────────────────────────
// Shell principal con bottom nav
// ─────────────────────────────────────────────────────────────────────────────

class LeagueHomeScreen extends StatefulWidget {
  const LeagueHomeScreen({super.key});

  @override
  State<LeagueHomeScreen> createState() => _LeagueHomeScreenState();
}

class _LeagueHomeScreenState extends State<LeagueHomeScreen> {
  int _tab = 0;
  List<Player> _myTeam = [];
  bool _teamGenerated = false;

  // ── Genera equipo 2+5+5+3 (15 jug.) con costo total ≈ _kBudget ──────────
  //
  // Algoritmo greedy por slot:
  //   targetPrice = presupuesto_restante / slots_restantes
  //   Ordena el pool por |precio - targetPrice| y elige al azar entre los 3
  //   más cercanos. Así el total converge a _kBudget con variación mínima.
  void _generateTeam(List<Player> allPlayers) {
    if (_teamGenerated || allPlayers.isEmpty) return;

    final rng = Random();
    double remaining = _kBudget;
    int slotsLeft = 15; // 2+5+5+3 (11 titulares + 4 banca)
    final team = <Player>[];

    void pickFromPool(List<Player> pool, int count) {
      final available = [...pool]..shuffle(rng); // shuffle rompe empates
      for (int i = 0; i < count && available.isNotEmpty; i++) {
        final targetPrice = remaining / slotsLeft;
        // Solo jugadores que quepan en el presupuesto restante
        final affordable = available.where((p) => p.price <= remaining).toList();
        if (affordable.isEmpty) break;
        affordable.sort((a, b) => (a.price - targetPrice)
            .abs()
            .compareTo((b.price - targetPrice).abs()));
        // Top 3 más cercanos → aleatorio entre ellos
        final k = min(3, affordable.length);
        final chosen = affordable[rng.nextInt(k)];
        team.add(chosen);
        remaining -= chosen.price;
        slotsLeft--;
        available.remove(chosen);
      }
    }

    pickFromPool(
        allPlayers.where((p) => p.position == PlayerPosition.arquero).toList(), 2);
    pickFromPool(
        allPlayers.where((p) => p.position == PlayerPosition.defensa).toList(), 5);
    pickFromPool(
        allPlayers.where((p) => p.position == PlayerPosition.volante).toList(), 5);
    pickFromPool(
        allPlayers.where((p) => p.position == PlayerPosition.delantero).toList(), 3);

    setState(() {
      _myTeam = team;
      _teamGenerated = true;
    });
  }

  @override
  Widget build(BuildContext context) {
    final c = context.watch<FantasyController>();

    // Genera equipo en cuanto lleguen los jugadores
    if (c.players.isNotEmpty && !_teamGenerated) {
      WidgetsBinding.instance.addPostFrameCallback((_) => _generateTeam(c.players));
    }

    final args = ModalRoute.of(context)?.settings.arguments;
    final leagueName = args is LeagueHomeArgs ? args.leagueName : 'Mi Liga';

    final user = AuthService.instance.currentUser;
    final rawName = user?.userMetadata?['full_name'] as String? ??
        user?.userMetadata?['name'] as String? ??
        user?.email?.split('@').first ??
        'Manager';

    final tabs = <Widget>[
      _InicioTab(leagueName: leagueName, userName: rawName),
      const _PosicionesTab(),
      _EquipoTab(team: _myTeam, loading: c.isLoading && !_teamGenerated),
      const _MercadoTab(),
      const _ActividadTab(),
    ];

    return Scaffold(
      backgroundColor: const Color(0xFF060814),
      body: IndexedStack(index: _tab, children: tabs),
      bottomNavigationBar: _LeagueNav(
        current: _tab,
        onTap: (i) => setState(() => _tab = i),
      ),
    );
  }
}

// ─────────────────────────────────────────────────────────────────────────────
// Bottom nav
// ─────────────────────────────────────────────────────────────────────────────

class _LeagueNav extends StatelessWidget {
  final int current;
  final ValueChanged<int> onTap;
  const _LeagueNav({required this.current, required this.onTap});

  @override
  Widget build(BuildContext context) {
    const items = [
      BottomNavigationBarItem(
        icon: Icon(Icons.home_rounded),
        label: 'Inicio',
      ),
      BottomNavigationBarItem(
        icon: Icon(Icons.leaderboard_rounded),
        label: 'Posiciones',
      ),
      BottomNavigationBarItem(
        icon: Icon(Icons.shield_rounded),
        label: 'Equipo',
      ),
      BottomNavigationBarItem(
        icon: Icon(Icons.storefront_rounded),
        label: 'Mercado',
      ),
      BottomNavigationBarItem(
        icon: Icon(Icons.timeline_rounded),
        label: 'Actividad',
      ),
    ];

    return BottomNavigationBar(
      currentIndex: current,
      onTap: onTap,
      type: BottomNavigationBarType.fixed,
      backgroundColor: const Color(0xFF0A0F1E),
      selectedItemColor: FLC.green,
      unselectedItemColor: Colors.white.withValues(alpha: 0.35),
      selectedFontSize: 10.5,
      unselectedFontSize: 10.5,
      selectedLabelStyle: const TextStyle(fontWeight: FontWeight.w700),
      elevation: 0,
      items: items,
    );
  }
}

// ─────────────────────────────────────────────────────────────────────────────
// TAB 0: INICIO
// ─────────────────────────────────────────────────────────────────────────────

class _InicioTab extends StatelessWidget {
  final String leagueName;
  final String userName;
  const _InicioTab({required this.leagueName, required this.userName});

  @override
  Widget build(BuildContext context) {
    final c = context.watch<FantasyController>();
    final cs = Theme.of(context).colorScheme;

    return Stack(
      children: [
        const _Background(),
        SafeArea(
          child: RefreshIndicator(
            color: FLC.green,
            backgroundColor: const Color(0xFF0D1220),
            onRefresh: c.loadInitial,
            child: ListView(
              padding: const EdgeInsets.fromLTRB(20, 14, 20, 20),
              children: [
                // ── Header ───────────────────────────────────────────
                Row(
                  children: [
                    _BackButton(),
                    const SizedBox(width: 12),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            leagueName,
                            style: Theme.of(context)
                                .textTheme
                                .titleLarge
                                ?.copyWith(fontWeight: FontWeight.w900),
                          ),
                          Text(
                            'Panel principal',
                            style: Theme.of(context)
                                .textTheme
                                .bodySmall
                                ?.copyWith(
                                    color:
                                        cs.onSurface.withValues(alpha: 0.65)),
                          ),
                        ],
                      ),
                    ),
                    _SeasonPill(text: 'Temporada 2026'),
                  ],
                ),
                const SizedBox(height: 16),

                // ── Tarjeta del manager ───────────────────────────────
                _GlassCard(
                  child: Padding(
                    padding: const EdgeInsets.all(16),
                    child: Row(
                      children: [
                        Container(
                          width: 46,
                          height: 46,
                          decoration: BoxDecoration(
                            borderRadius: BorderRadius.circular(16),
                            color: cs.primary.withValues(alpha: 0.14),
                            border: Border.all(
                                color: cs.primary.withValues(alpha: 0.35)),
                          ),
                          child: Icon(Icons.person_rounded, color: cs.primary),
                        ),
                        const SizedBox(width: 12),
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(
                                userName,
                                style: Theme.of(context)
                                    .textTheme
                                    .titleMedium
                                    ?.copyWith(fontWeight: FontWeight.w900),
                                overflow: TextOverflow.ellipsis,
                              ),
                              const SizedBox(height: 2),
                              Text(
                                'Manager · Primera División Chile',
                                style: Theme.of(context)
                                    .textTheme
                                    .bodySmall
                                    ?.copyWith(
                                        color: cs.onSurface
                                            .withValues(alpha: 0.65)),
                              ),
                            ],
                          ),
                        ),
                        const SizedBox(width: 10),
                        const _StatPill(label: 'Puntos', value: '0'),
                      ],
                    ),
                  ),
                ),
                const SizedBox(height: 12),

                // ── Acciones rápidas ──────────────────────────────────
                _QuickActionsRow(
                  onMiEquipo: () => Navigator.of(context).pushNamed(
                    AppRoutes.shell,
                    arguments: const ShellArgs(initialIndex: 4),
                  ),
                  onMercado: () => Navigator.of(context).pushNamed(
                    AppRoutes.shell,
                    arguments: const ShellArgs(initialIndex: 3),
                  ),
                  onTabla: () => Navigator.of(context).pushNamed(
                    AppRoutes.shell,
                    arguments: const ShellArgs(initialIndex: 1),
                  ),
                  onCalendario: () => Navigator.of(context).pushNamed(
                    AppRoutes.shell,
                    arguments: const ShellArgs(initialIndex: 2),
                  ),
                ),
                const SizedBox(height: 14),

                // ── Próximo partido + cierre ──────────────────────────
                _SectionTitle(
                  title: 'Próximo partido',
                  subtitle: 'Planifica tus cambios antes del cierre',
                ),
                const SizedBox(height: 10),
                _NextFixtureCard(fixtures: c.fixtures),
                const SizedBox(height: 8),
                _DeadlineBanner(fixtures: c.fixtures),
                const SizedBox(height: 14),

                // ── Tabla ─────────────────────────────────────────────
                _SectionTitle(
                  title: 'Tabla (Top 6)',
                  subtitle: 'Posiciones actuales de la liga',
                ),
                const SizedBox(height: 10),
                _StandingsPreview(rows: c.standings),
                const SizedBox(height: 14),

                // ── Jugadores destacados ──────────────────────────────
                _SectionTitle(
                  title: 'Jugadores destacados',
                  subtitle: 'Los que más subieron de precio (últimas 5 fechas)',
                ),
                const SizedBox(height: 10),
                _TopPlayers(players: c.players),

                if (c.isLoading && c.players.isEmpty) ...[
                  const SizedBox(height: 24),
                  const Center(
                      child: CircularProgressIndicator(color: FLC.green)),
                ],
                if (c.errorMessage != null) ...[
                  const SizedBox(height: 16),
                  Text(
                    c.errorMessage!,
                    textAlign: TextAlign.center,
                    style: Theme.of(context)
                        .textTheme
                        .bodySmall
                        ?.copyWith(color: cs.error),
                  ),
                ],
              ],
            ),
          ),
        ),
      ],
    );
  }
}

// ─────────────────────────────────────────────────────────────────────────────
// TAB 1: POSICIONES
// ─────────────────────────────────────────────────────────────────────────────

class _PosicionesTab extends StatelessWidget {
  const _PosicionesTab();

  @override
  Widget build(BuildContext context) {
    return const _PlaceholderTab(
      icon: Icons.leaderboard_rounded,
      title: 'Posiciones',
      subtitle:
          'Aquí verás el ranking de todos los managers de la liga con sus puntos acumulados.',
    );
  }
}

// ─────────────────────────────────────────────────────────────────────────────
// TAB 2: EQUIPO  (Plantilla | Alineación)
// ─────────────────────────────────────────────────────────────────────────────

class _EquipoTab extends StatefulWidget {
  final List<Player> team;
  final bool loading;
  const _EquipoTab({required this.team, required this.loading});

  @override
  State<_EquipoTab> createState() => _EquipoTabState();
}

class _EquipoTabState extends State<_EquipoTab> {
  int _subTab = 0; // 0 = Plantilla, 1 = Alineación

  double get _totalSpent =>
      widget.team.fold(0.0, (sum, p) => sum + p.price);

  @override
  Widget build(BuildContext context) {
    final team = widget.team;
    final loading = widget.loading;

    return Stack(
      children: [
        const _Background(),
        SafeArea(
          child: Column(
            children: [
              // ── App bar ────────────────────────────────────────────
              Padding(
                padding: const EdgeInsets.fromLTRB(20, 14, 20, 0),
                child: Row(
                  children: [
                    _BackButton(),
                    const SizedBox(width: 12),
                    const Expanded(
                      child: Text(
                        'Mi Equipo',
                        style: TextStyle(
                          color: Colors.white,
                          fontSize: 20,
                          fontWeight: FontWeight.w900,
                          letterSpacing: -0.3,
                        ),
                      ),
                    ),
                  ],
                ),
              ),

              // ── Sub-tab bar ────────────────────────────────────────
              Padding(
                padding: const EdgeInsets.fromLTRB(20, 14, 20, 0),
                child: _SubTabBar(
                  labels: const ['Plantilla', 'Alineación'],
                  selected: _subTab,
                  onSelect: (i) => setState(() => _subTab = i),
                ),
              ),

              // ── Stats rápidas (solo Plantilla) ─────────────────────
              if (_subTab == 0 && !loading && team.isNotEmpty)
                Padding(
                  padding: const EdgeInsets.fromLTRB(20, 12, 20, 0),
                  child: _SquadStats(
                    playerCount: team.length,
                    teamValue: _totalSpent,
                    budget: _kBudget,
                  ),
                ),

              const SizedBox(height: 4),

              // ── Contenido ──────────────────────────────────────────
              Expanded(
                child: loading
                    ? const Center(
                        child: CircularProgressIndicator(
                            color: FLC.green, strokeWidth: 2))
                    : _subTab == 0
                        ? _PlantillaView(team: team)
                        : _AlineacionView(team: team),
              ),
            ],
          ),
        ),
      ],
    );
  }
}

// ── Sub-tab bar con línea animada ─────────────────────────────────────────────

class _SubTabBar extends StatelessWidget {
  final List<String> labels;
  final int selected;
  final ValueChanged<int> onSelect;
  const _SubTabBar(
      {required this.labels,
      required this.selected,
      required this.onSelect});

  @override
  Widget build(BuildContext context) {
    return Row(
      children: List.generate(labels.length, (i) {
        final active = i == selected;
        return Expanded(
          child: GestureDetector(
            onTap: () => onSelect(i),
            child: Column(
              children: [
                Text(
                  labels[i],
                  style: TextStyle(
                    color: active
                        ? Colors.white
                        : Colors.white.withValues(alpha: 0.35),
                    fontSize: 14,
                    fontWeight:
                        active ? FontWeight.w800 : FontWeight.w500,
                  ),
                ),
                const SizedBox(height: 8),
                AnimatedContainer(
                  duration: const Duration(milliseconds: 200),
                  height: 2.5,
                  decoration: BoxDecoration(
                    color: active
                        ? FLC.green
                        : Colors.white.withValues(alpha: 0.08),
                    borderRadius: BorderRadius.circular(999),
                  ),
                ),
              ],
            ),
          ),
        );
      }),
    );
  }
}

// ── Stats rápidas ─────────────────────────────────────────────────────────────

class _SquadStats extends StatelessWidget {
  final int playerCount;
  final double teamValue;
  final double budget;
  const _SquadStats(
      {required this.playerCount,
      required this.teamValue,
      required this.budget});

  @override
  Widget build(BuildContext context) {
    final remaining = budget - teamValue;
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 10),
      decoration: BoxDecoration(
        color: Colors.white.withValues(alpha: 0.04),
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: Colors.white.withValues(alpha: 0.08)),
      ),
      child: Row(
        children: [
          _StatItem(
            label: 'FICHAJES',
            value: '$playerCount/14',
          ),
          Container(
              width: 1,
              height: 28,
              color: Colors.white.withValues(alpha: 0.10),
              margin: const EdgeInsets.symmetric(horizontal: 16)),
          _StatItem(
            label: 'VALOR PLANTILLA',
            value: '\$${teamValue.toStringAsFixed(2)}M',
          ),
          Container(
              width: 1,
              height: 28,
              color: Colors.white.withValues(alpha: 0.10),
              margin: const EdgeInsets.symmetric(horizontal: 16)),
          _StatItem(
            label: 'DISPONIBLE',
            value: '\$${remaining.toStringAsFixed(2)}M',
            valueColor: remaining >= 0 ? FLC.green : const Color(0xFFEF4444),
          ),
        ],
      ),
    );
  }
}

class _StatItem extends StatelessWidget {
  final String label;
  final String value;
  final Color? valueColor;
  const _StatItem(
      {required this.label, required this.value, this.valueColor});

  @override
  Widget build(BuildContext context) {
    return Expanded(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            label,
            style: TextStyle(
              color: Colors.white.withValues(alpha: 0.40),
              fontSize: 9.5,
              fontWeight: FontWeight.w700,
              letterSpacing: 0.6,
            ),
          ),
          const SizedBox(height: 2),
          Text(
            value,
            style: TextStyle(
              color: valueColor ?? Colors.white,
              fontSize: 13,
              fontWeight: FontWeight.w800,
            ),
          ),
        ],
      ),
    );
  }
}

// ── Vista Plantilla ───────────────────────────────────────────────────────────

class _PlantillaView extends StatelessWidget {
  final List<Player> team;
  const _PlantillaView({required this.team});

  @override
  Widget build(BuildContext context) {
    if (team.isEmpty) {
      return const Center(
        child: Text('Cargando jugadores…',
            style: TextStyle(color: FLC.textMuted)),
      );
    }

    final c = context.watch<FantasyController>();
    // Rondas jugadas = jornadas que tienen algún partido finalizado
    final playedRounds = c.fixtures
        .where((f) => f.isPlayed)
        .map((f) => f.round)
        .toSet()
        .length;
    final roundsPlayed = playedRounds > 0 ? playedRounds : 1;

    const order = [
      PlayerPosition.arquero,
      PlayerPosition.defensa,
      PlayerPosition.volante,
      PlayerPosition.delantero,
    ];

    return ListView(
      padding: const EdgeInsets.fromLTRB(16, 12, 16, 32),
      children: [
        for (final pos in order)
          ...team
              .where((p) => p.position == pos)
              .map((p) => Padding(
                    padding: const EdgeInsets.only(bottom: 10),
                    child: _PlayerCard(player: p, roundsPlayed: roundsPlayed),
                  )),
      ],
    );
  }
}

// ── Vista Alineación ──────────────────────────────────────────────────────────

/// Formaciones disponibles (defensas-medios-delanteros; +1 arquero = 11).
const List<String> _kFormations = [
  '5-4-1', '5-3-2', '5-2-3', '4-5-1', '4-4-2', '4-3-3',
  '4-2-4', '3-6-1', '3-5-2', '3-4-3', '3-3-4',
];

List<int> _fmCounts(String f) => f.split('-').map(int.parse).toList(); // [def, mid, fwd]

class _AlineacionView extends StatefulWidget {
  final List<Player> team;
  const _AlineacionView({required this.team});

  @override
  State<_AlineacionView> createState() => _AlineacionViewState();
}

class _AlineacionViewState extends State<_AlineacionView> {
  String _formation = '4-4-2';
  String? _captainId;
  Player? _sel;
  late Map<PlayerPosition, List<Player>> _byPos;

  @override
  void initState() {
    super.initState();
    _rebuild();
  }

  @override
  void didUpdateWidget(covariant _AlineacionView old) {
    super.didUpdateWidget(old);
    if (old.team != widget.team) _rebuild();
  }

  void _rebuild() {
    // Por posición, ordenados por puntos. Los primeros N (según formación) son titulares.
    _byPos = {
      for (final pos in PlayerPosition.values)
        pos: (widget.team.where((p) => p.position == pos).toList()
          ..sort((a, b) => b.points.compareTo(a.points))),
    };
  }

  int _count(PlayerPosition pos) {
    final c = _fmCounts(_formation);
    return switch (pos) {
      PlayerPosition.arquero => 1,
      PlayerPosition.defensa => c[0],
      PlayerPosition.volante => c[1],
      PlayerPosition.delantero => c[2],
    };
  }

  List<Player> _starters(PlayerPosition pos) =>
      (_byPos[pos] ?? const []).take(_count(pos)).toList();

  List<Player> get _bench {
    final out = <Player>[];
    for (final pos in PlayerPosition.values) {
      out.addAll((_byPos[pos] ?? const []).skip(_count(pos)));
    }
    return out;
  }

  void _tap(Player p) {
    if (_sel == null) {
      setState(() => _sel = p);
    } else if (_sel!.id == p.id) {
      setState(() => _sel = null);
    } else if (_sel!.position == p.position) {
      // Intercambiar dentro de la posición (titular ↔ banca o titular ↔ titular)
      final list = _byPos[p.position]!;
      final i = list.indexWhere((x) => x.id == _sel!.id);
      final j = list.indexWhere((x) => x.id == p.id);
      if (i >= 0 && j >= 0) {
        final t = list[i];
        list[i] = list[j];
        list[j] = t;
      }
      setState(() => _sel = null);
    } else {
      setState(() => _sel = p); // distinta posición → reselecciona
    }
  }

  @override
  Widget build(BuildContext context) {
    return ListView(
      padding: const EdgeInsets.fromLTRB(16, 4, 16, 24),
      children: [
        _formationBar(),
        const SizedBox(height: 14),
        _pitch(),
        const SizedBox(height: 14),
        if (_sel != null) _selPanel() else _benchPanel(),
      ],
    );
  }

  Widget _formationBar() {
    return SizedBox(
      height: 36,
      child: ListView.separated(
        scrollDirection: Axis.horizontal,
        itemCount: _kFormations.length,
        separatorBuilder: (_, __) => const SizedBox(width: 8),
        itemBuilder: (_, i) {
          final f = _kFormations[i];
          final on = f == _formation;
          return GestureDetector(
            onTap: () => setState(() {
              _formation = f;
              _sel = null;
            }),
            child: Container(
              alignment: Alignment.center,
              padding: const EdgeInsets.symmetric(horizontal: 14),
              decoration: BoxDecoration(
                borderRadius: BorderRadius.circular(20),
                color: on ? FLC.green : Colors.white10,
                border: Border.all(color: on ? FLC.green : Colors.white24),
              ),
              child: Text(f,
                  style: TextStyle(
                      color: on ? Colors.black : Colors.white,
                      fontWeight: FontWeight.w800,
                      fontSize: 13)),
            ),
          );
        },
      ),
    );
  }

  Widget _pitch() {
    return Container(
      padding: const EdgeInsets.symmetric(vertical: 14, horizontal: 6),
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(18),
        gradient: const LinearGradient(
          begin: Alignment.topCenter,
          end: Alignment.bottomCenter,
          colors: [Color(0xFF0E3D24), Color(0xFF0A2A19)],
        ),
        border: Border.all(color: Colors.white10),
      ),
      child: Column(
        children: [
          _line(PlayerPosition.delantero),
          _line(PlayerPosition.volante),
          _line(PlayerPosition.defensa),
          _line(PlayerPosition.arquero),
        ],
      ),
    );
  }

  Widget _line(PlayerPosition pos) {
    final starters = _starters(pos);
    final n = _count(pos);
    final chips = <Widget>[
      for (int i = 0; i < n; i++)
        _chip(i < starters.length ? starters[i] : null),
    ];
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 6),
      child: _rowOf(chips),
    );
  }

  /// Fila de chips centrada y escalada para no desbordar (ej. línea de 6 medios).
  Widget _rowOf(List<Widget> chips) {
    final kids = <Widget>[];
    for (int i = 0; i < chips.length; i++) {
      if (i > 0) kids.add(const SizedBox(width: 12));
      kids.add(chips[i]);
    }
    return FittedBox(
      fit: BoxFit.scaleDown,
      child: Row(mainAxisSize: MainAxisSize.min, children: kids),
    );
  }

  Widget _chip(Player? p) {
    final selected = p != null && _sel?.id == p.id;
    final isCap = p != null && _captainId == p.id;
    return GestureDetector(
      behavior: HitTestBehavior.opaque,
      onTap: p == null ? null : () => _tap(p),
      child: SizedBox(
        width: 56,
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Stack(
              clipBehavior: Clip.none,
              children: [
                Container(
                  padding: const EdgeInsets.all(2),
                  decoration: BoxDecoration(
                    borderRadius: BorderRadius.circular(14),
                    border: Border.all(
                        color: selected ? FLC.green : Colors.transparent,
                        width: 2),
                  ),
                  child: p == null
                      ? Container(
                          width: 38,
                          height: 38,
                          decoration: BoxDecoration(
                            borderRadius: BorderRadius.circular(12),
                            color: Colors.white10,
                            border: Border.all(color: Colors.white24),
                          ),
                          child: const Icon(Icons.add,
                              color: Colors.white30, size: 18),
                        )
                      : _TeamBadge(team: p.team, size: 38),
                ),
                if (isCap)
                  Positioned(
                    top: -3,
                    right: -3,
                    child: Container(
                      width: 18,
                      height: 18,
                      decoration: BoxDecoration(
                        shape: BoxShape.circle,
                        color: FLC.green,
                        border: Border.all(color: Colors.black, width: 1),
                      ),
                      child: const Center(
                        child: Text('C',
                            style: TextStyle(
                                color: Colors.black,
                                fontSize: 10,
                                fontWeight: FontWeight.w900)),
                      ),
                    ),
                  ),
              ],
            ),
            const SizedBox(height: 3),
            Text(
              p == null ? '—' : p.name.split(' ').last,
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              textAlign: TextAlign.center,
              style: TextStyle(
                  color: p == null ? Colors.white38 : Colors.white,
                  fontSize: 10.5,
                  fontWeight: FontWeight.w700),
            ),
            if (p != null)
              Text('${p.points}',
                  style: TextStyle(
                      color: FLC.green,
                      fontSize: 10,
                      fontWeight: FontWeight.w800)),
          ],
        ),
      ),
    );
  }

  Widget _benchPanel() {
    final bench = _bench;
    return Container(
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(14),
        color: Colors.white.withValues(alpha: 0.04),
        border: Border.all(color: Colors.white10),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              const Icon(Icons.event_seat_rounded,
                  size: 16, color: FLC.textMuted),
              const SizedBox(width: 6),
              Text('Banca (${bench.length})',
                  style: const TextStyle(
                      color: Colors.white,
                      fontWeight: FontWeight.w800,
                      fontSize: 13)),
              const Spacer(),
              Text('Toca para intercambiar',
                  style: TextStyle(color: FLC.textMuted, fontSize: 11)),
            ],
          ),
          const SizedBox(height: 10),
          if (bench.isEmpty)
            Text('Sin suplentes para esta formación',
                style: TextStyle(color: FLC.textMuted, fontSize: 12))
          else
            _rowOf(bench.map(_chip).toList()),
        ],
      ),
    );
  }

  Widget _selPanel() {
    final p = _sel!;
    final isCap = _captainId == p.id;
    return Container(
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(14),
        color: FLC.green.withValues(alpha: 0.10),
        border: Border.all(color: FLC.green.withValues(alpha: 0.5)),
      ),
      child: Row(
        children: [
          _TeamBadge(team: p.team, size: 36),
          const SizedBox(width: 10),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(p.name,
                    style: const TextStyle(
                        color: Colors.white, fontWeight: FontWeight.w800),
                    overflow: TextOverflow.ellipsis),
                const SizedBox(height: 2),
                Text('Toca otro de su posición para intercambiar',
                    style: TextStyle(color: FLC.textMuted, fontSize: 11)),
              ],
            ),
          ),
          const SizedBox(width: 8),
          TextButton(
            onPressed: () => setState(() {
              _captainId = isCap ? null : p.id;
              _sel = null;
            }),
            style: TextButton.styleFrom(
              backgroundColor: isCap ? Colors.white12 : FLC.green,
              foregroundColor: isCap ? Colors.white : Colors.black,
              padding:
                  const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
            ),
            child: Text(isCap ? 'Quitar capitán' : 'Hacer capitán',
                style: const TextStyle(
                    fontWeight: FontWeight.w800, fontSize: 12)),
          ),
        ],
      ),
    );
  }
}

// ── Helpers ───────────────────────────────────────────────────────────────────

/// Convierte millones (1.09) → "1.090.000"
String _fmtPrice(double millions) {
  final v = (millions * 1000000).round();
  final s = v.toString();
  final buf = StringBuffer();
  for (int i = 0; i < s.length; i++) {
    if (i > 0 && (s.length - i) % 3 == 0) buf.write('.');
    buf.write(s[i]);
  }
  return buf.toString();
}

// ── Tarjeta de jugador ────────────────────────────────────────────────────────

class _PlayerCard extends StatelessWidget {
  final Player player;
  final int roundsPlayed;
  const _PlayerCard({required this.player, required this.roundsPlayed});

  static const _posLabel = {
    PlayerPosition.arquero: 'ARQ',
    PlayerPosition.defensa: 'DEF',
    PlayerPosition.volante: 'VOL',
    PlayerPosition.delantero: 'DEL',
  };
  static const _posColor = {
    PlayerPosition.arquero: Color(0xFFFBBF24),
    PlayerPosition.defensa: Color(0xFF60A5FA),
    PlayerPosition.volante: Color(0xFF34D399),
    PlayerPosition.delantero: Color(0xFFF97316),
  };

  @override
  Widget build(BuildContext context) {
    final posLabel = _posLabel[player.position] ?? '';
    final posColor = _posColor[player.position] ?? FLC.green;
    final avg = roundsPlayed > 0
        ? (player.points / roundsPlayed).toStringAsFixed(1)
        : '—';

    return Container(
      decoration: BoxDecoration(
        color: const Color(0xFF111827),
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: Colors.white.withValues(alpha: 0.08)),
      ),
      clipBehavior: Clip.hardEdge,
      child: IntrinsicHeight(
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
          // ── Panel izquierdo ──────────────────────────────────────
          Container(
            width: 76,
            constraints: const BoxConstraints(minHeight: 120),
            decoration: BoxDecoration(
              gradient: LinearGradient(
                begin: Alignment.topLeft,
                end: Alignment.bottomRight,
                colors: [
                  posColor.withValues(alpha: 0.22),
                  posColor.withValues(alpha: 0.06),
                ],
              ),
            ),
            child: Stack(
              alignment: Alignment.center,
              children: [
                TeamCrest(team: player.team, size: 52),
                Positioned(
                  left: 0, top: 0, bottom: 0,
                  child: Container(width: 3, color: posColor),
                ),
              ],
            ),
          ),

          // ── Contenido derecho ────────────────────────────────────
          Expanded(
            child: Padding(
              padding: const EdgeInsets.fromLTRB(12, 10, 12, 10),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [

                  // ── Fila 1: chip + nombre + puntos ───────────────
                  Row(
                    crossAxisAlignment: CrossAxisAlignment.center,
                    children: [
                      Container(
                        padding: const EdgeInsets.symmetric(
                            horizontal: 6, vertical: 2),
                        decoration: BoxDecoration(
                          color: posColor,
                          borderRadius: BorderRadius.circular(4),
                        ),
                        child: Text(
                          posLabel,
                          style: const TextStyle(
                            color: Colors.black,
                            fontSize: 9.5,
                            fontWeight: FontWeight.w900,
                            letterSpacing: 0.3,
                          ),
                        ),
                      ),
                      const SizedBox(width: 7),
                      Expanded(
                        child: Text(
                          player.name,
                          style: const TextStyle(
                            color: Colors.white,
                            fontSize: 14,
                            fontWeight: FontWeight.w800,
                          ),
                          overflow: TextOverflow.ellipsis,
                        ),
                      ),
                      const SizedBox(width: 6),
                      Text(
                        '${player.points}',
                        style: const TextStyle(
                          color: Colors.white,
                          fontSize: 24,
                          fontWeight: FontWeight.w900,
                          letterSpacing: -1,
                        ),
                      ),
                    ],
                  ),

                  const SizedBox(height: 4),

                  // ── Fila 2: PTS label + disponible + promedio ─────
                  Row(
                    children: [
                      Text(
                        'PTS',
                        style: TextStyle(
                          color: Colors.white.withValues(alpha: 0.35),
                          fontSize: 9.5,
                          fontWeight: FontWeight.w800,
                          letterSpacing: 0.6,
                        ),
                      ),
                      const SizedBox(width: 8),
                      Icon(Icons.check_circle_rounded,
                          size: 12,
                          color: FLC.green.withValues(alpha: 0.85)),
                      const SizedBox(width: 3),
                      Text(
                        'Disponible',
                        style: TextStyle(
                          color: FLC.green.withValues(alpha: 0.85),
                          fontSize: 11,
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                      const Spacer(),
                      Text(
                        'PROM $avg',
                        style: TextStyle(
                          color: Colors.white.withValues(alpha: 0.40),
                          fontSize: 10.5,
                          fontWeight: FontWeight.w700,
                        ),
                      ),
                    ],
                  ),

                  const SizedBox(height: 8),

                  // ── Fila 3: últimas 5 jornadas ────────────────────
                  Row(
                    children: List.generate(5, (i) {
                      final pts = player.roundPoints;
                      final val = i < pts.length ? pts[i] : null;
                      return Padding(
                        padding: const EdgeInsets.only(right: 4),
                        child: _RoundBox(value: val),
                      );
                    }),
                  ),

                  const SizedBox(height: 8),

                  // ── Fila 4: precio (amarillo) + acciones ──────────
                  Row(
                    crossAxisAlignment: CrossAxisAlignment.center,
                    children: [
                      Text(
                        _fmtPrice(player.price),
                        style: const TextStyle(
                          color: Color(0xFFFBBF24),
                          fontSize: 12.5,
                          fontWeight: FontWeight.w700,
                        ),
                      ),
                      const Spacer(),
                      GestureDetector(
                        onTap: () {},
                        child: Container(
                          padding: const EdgeInsets.symmetric(
                              horizontal: 12, vertical: 5),
                          decoration: BoxDecoration(
                            color: const Color(0xFFEF4444)
                                .withValues(alpha: 0.15),
                            borderRadius: BorderRadius.circular(8),
                            border: Border.all(
                              color: const Color(0xFFEF4444)
                                  .withValues(alpha: 0.35),
                            ),
                          ),
                          child: const Text(
                            'Acciones',
                            style: TextStyle(
                              color: Color(0xFFEF4444),
                              fontSize: 11.5,
                              fontWeight: FontWeight.w700,
                            ),
                          ),
                        ),
                      ),
                    ],
                  ),
                ],
              ),
            ),
          ),
        ],
      ),       // Row
    ),         // IntrinsicHeight
  );
}
}

// ── Caja de puntos por jornada ────────────────────────────────────────────────

class _RoundBox extends StatelessWidget {
  final int? value;
  const _RoundBox({this.value});

  @override
  Widget build(BuildContext context) {
    Color bg;
    if (value == null) {
      bg = Colors.white.withValues(alpha: 0.07);
    } else if (value! >= 8) {
      bg = const Color(0xFF34D399).withValues(alpha: 0.28);
    } else if (value! >= 4) {
      bg = const Color(0xFFFBBF24).withValues(alpha: 0.28);
    } else if (value! > 0) {
      bg = const Color(0xFF60A5FA).withValues(alpha: 0.28);
    } else {
      bg = Colors.white.withValues(alpha: 0.07);
    }

    return Container(
      width: 28,
      height: 22,
      decoration: BoxDecoration(
        color: bg,
        borderRadius: BorderRadius.circular(5),
      ),
      alignment: Alignment.center,
      child: Text(
        value == null
            ? '–'
            : value! > 0
                ? '+$value'
                : '$value',
        style: TextStyle(
          color: value != null
              ? Colors.white
              : Colors.white.withValues(alpha: 0.25),
          fontSize: 10,
          fontWeight: FontWeight.w700,
        ),
      ),
    );
  }
}

// ─────────────────────────────────────────────────────────────────────────────
// TAB 3: MERCADO
// ─────────────────────────────────────────────────────────────────────────────

class _MercadoTab extends StatelessWidget {
  const _MercadoTab();

  @override
  Widget build(BuildContext context) {
    return const _PlaceholderTab(
      icon: Icons.storefront_rounded,
      title: 'Mercado',
      subtitle:
          'Aquí podrás fichar jugadores libres, hacer ofertas y gestionar tus transferencias.',
    );
  }
}

// ─────────────────────────────────────────────────────────────────────────────
// TAB 4: ACTIVIDAD
// ─────────────────────────────────────────────────────────────────────────────

class _ActividadTab extends StatelessWidget {
  const _ActividadTab();

  @override
  Widget build(BuildContext context) {
    return const _PlaceholderTab(
      icon: Icons.timeline_rounded,
      title: 'Actividad',
      subtitle:
          'Aquí verás el historial de movimientos de la liga: fichajes, ventas y puntuaciones.',
    );
  }
}

// ─────────────────────────────────────────────────────────────────────────────
// Placeholder genérico
// ─────────────────────────────────────────────────────────────────────────────

class _PlaceholderTab extends StatelessWidget {
  final IconData icon;
  final String title;
  final String subtitle;
  const _PlaceholderTab({
    required this.icon,
    required this.title,
    required this.subtitle,
  });

  @override
  Widget build(BuildContext context) {
    return Stack(
      children: [
        const _Background(),
        Center(
          child: Padding(
            padding: const EdgeInsets.all(32),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                Container(
                  width: 72,
                  height: 72,
                  decoration: BoxDecoration(
                    borderRadius: BorderRadius.circular(22),
                    color: FLC.green.withValues(alpha: 0.10),
                    border: Border.all(
                        color: FLC.green.withValues(alpha: 0.25)),
                  ),
                  child: Icon(icon, color: FLC.green, size: 34),
                ),
                const SizedBox(height: 20),
                Text(
                  title,
                  style: const TextStyle(
                    color: Colors.white,
                    fontSize: 20,
                    fontWeight: FontWeight.w800,
                  ),
                ),
                const SizedBox(height: 8),
                Text(
                  subtitle,
                  textAlign: TextAlign.center,
                  style: const TextStyle(
                    color: FLC.textMuted,
                    fontSize: 13.5,
                    height: 1.5,
                  ),
                ),
                const SizedBox(height: 20),
                Container(
                  padding: const EdgeInsets.symmetric(
                      horizontal: 16, vertical: 6),
                  decoration: BoxDecoration(
                    color: FLC.blue.withValues(alpha: 0.10),
                    borderRadius: BorderRadius.circular(999),
                    border: Border.all(
                        color: FLC.blue.withValues(alpha: 0.25)),
                  ),
                  child: const Text(
                    'Próximamente',
                    style: TextStyle(
                      color: FLC.blue,
                      fontSize: 12,
                      fontWeight: FontWeight.w700,
                    ),
                  ),
                ),
              ],
            ),
          ),
        ),
      ],
    );
  }
}

// ─────────────────────────────────────────────────────────────────────────────
// Shared widgets
// ─────────────────────────────────────────────────────────────────────────────

class _Background extends StatelessWidget {
  const _Background();

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    return Container(
      decoration: const BoxDecoration(
        gradient: LinearGradient(
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
          colors: [Color(0xFF060814), Color(0xFF050A10), Color(0xFF04070B)],
        ),
      ),
      child: Stack(
        children: [
          Positioned(
            top: -80,
            right: -120,
            child: _GlowOrb(color: cs.primary, size: 260, opacity: 0.18),
          ),
          const Positioned(
            bottom: -120,
            left: -120,
            child: _GlowOrb(
                color: Color(0xFF60A5FA), size: 280, opacity: 0.10),
          ),
          Positioned.fill(
            child: CustomPaint(painter: _GridPainter(color: cs.outline)),
          ),
        ],
      ),
    );
  }
}

class _GlowOrb extends StatelessWidget {
  final Color color;
  final double size;
  final double opacity;
  const _GlowOrb(
      {required this.color, required this.size, required this.opacity});

  @override
  Widget build(BuildContext context) {
    return IgnorePointer(
      child: ImageFiltered(
        imageFilter: ImageFilter.blur(sigmaX: 40, sigmaY: 40),
        child: Container(
          width: size,
          height: size,
          decoration: BoxDecoration(
            shape: BoxShape.circle,
            color: color.withValues(alpha: opacity),
          ),
        ),
      ),
    );
  }
}

class _GridPainter extends CustomPainter {
  final Color color;
  const _GridPainter({required this.color});

  @override
  void paint(Canvas canvas, Size size) {
    final paint = Paint()
      ..color = color.withValues(alpha: 0.25)
      ..strokeWidth = 1;
    const gap = 34.0;
    for (double x = 0; x <= size.width; x += gap) {
      canvas.drawLine(Offset(x, 0), Offset(x, size.height), paint);
    }
    for (double y = 0; y <= size.height; y += gap) {
      canvas.drawLine(Offset(0, y), Offset(size.width, y), paint);
    }
  }

  @override
  bool shouldRepaint(covariant _GridPainter old) => old.color != color;
}

class _BackButton extends StatelessWidget {
  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    return InkWell(
      borderRadius: BorderRadius.circular(14),
      onTap: () => Navigator.of(context).maybePop(),
      child: Container(
        width: 42,
        height: 42,
        decoration: BoxDecoration(
          borderRadius: BorderRadius.circular(14),
          color: cs.surface.withValues(alpha: 0.55),
          border: Border.all(color: cs.outline.withValues(alpha: 0.8)),
        ),
        child: Icon(
          Icons.arrow_back_ios_new_rounded,
          size: 18,
          color: cs.onSurface.withValues(alpha: 0.9),
        ),
      ),
    );
  }
}

class _SeasonPill extends StatelessWidget {
  final String text;
  const _SeasonPill({required this.text});

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(999),
        color: cs.primary.withValues(alpha: 0.14),
        border: Border.all(color: cs.primary.withValues(alpha: 0.5)),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(Icons.auto_awesome, size: 16, color: cs.primary),
          const SizedBox(width: 6),
          Text(
            text,
            style: Theme.of(context).textTheme.labelMedium?.copyWith(
                  color: cs.primary,
                  fontWeight: FontWeight.w800,
                ),
          ),
        ],
      ),
    );
  }
}

class _GlassCard extends StatelessWidget {
  final Widget child;
  const _GlassCard({required this.child});

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    return ClipRRect(
      borderRadius: BorderRadius.circular(18),
      child: BackdropFilter(
        filter: ImageFilter.blur(sigmaX: 10, sigmaY: 10),
        child: Container(
          decoration: BoxDecoration(
            color: cs.surface.withValues(alpha: 0.62),
            borderRadius: BorderRadius.circular(18),
            border: Border.all(color: cs.outline.withValues(alpha: 0.7)),
          ),
          child: child,
        ),
      ),
    );
  }
}

class _StatPill extends StatelessWidget {
  final String label;
  final String value;
  const _StatPill({required this.label, required this.value});

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 8),
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(12),
        color: cs.surfaceContainerHighest.withValues(alpha: 0.55),
        border: Border.all(color: cs.outline.withValues(alpha: 0.7)),
      ),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.center,
        children: [
          Text(
            label,
            style: Theme.of(context).textTheme.labelSmall?.copyWith(
                  color: cs.onSurface.withValues(alpha: 0.6),
                  fontWeight: FontWeight.w700,
                ),
          ),
          const SizedBox(height: 2),
          Text(
            value,
            style: Theme.of(context)
                .textTheme
                .titleMedium
                ?.copyWith(fontWeight: FontWeight.w900),
          ),
        ],
      ),
    );
  }
}

class _QuickActionsRow extends StatelessWidget {
  final VoidCallback onMiEquipo;
  final VoidCallback onMercado;
  final VoidCallback onTabla;
  final VoidCallback onCalendario;

  const _QuickActionsRow({
    required this.onMiEquipo,
    required this.onMercado,
    required this.onTabla,
    required this.onCalendario,
  });

  @override
  Widget build(BuildContext context) {
    return Row(
      children: [
        Expanded(
            child: _QuickAction(
                title: 'Mi equipo',
                icon: Icons.shield_outlined,
                onTap: onMiEquipo)),
        const SizedBox(width: 10),
        Expanded(
            child: _QuickAction(
                title: 'Mercado',
                icon: Icons.storefront_outlined,
                onTap: onMercado)),
        const SizedBox(width: 10),
        Expanded(
            child: _QuickAction(
                title: 'Tabla',
                icon: Icons.leaderboard_outlined,
                onTap: onTabla)),
        const SizedBox(width: 10),
        Expanded(
            child: _QuickAction(
                title: 'Fechas',
                icon: Icons.calendar_month_outlined,
                onTap: onCalendario)),
      ],
    );
  }
}

class _QuickAction extends StatelessWidget {
  final String title;
  final IconData icon;
  final VoidCallback onTap;
  const _QuickAction(
      {required this.title, required this.icon, required this.onTap});

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    return InkWell(
      borderRadius: BorderRadius.circular(18),
      onTap: onTap,
      child: _GlassCard(
        child: Padding(
          padding: const EdgeInsets.symmetric(vertical: 12),
          child: Column(
            children: [
              Icon(icon, color: cs.primary),
              const SizedBox(height: 6),
              Text(title,
                  style: Theme.of(context)
                      .textTheme
                      .labelMedium
                      ?.copyWith(fontWeight: FontWeight.w800)),
            ],
          ),
        ),
      ),
    );
  }
}

class _SectionTitle extends StatelessWidget {
  final String title;
  final String subtitle;
  const _SectionTitle({required this.title, required this.subtitle});

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(title,
            style: Theme.of(context)
                .textTheme
                .titleMedium
                ?.copyWith(fontWeight: FontWeight.w900)),
        const SizedBox(height: 4),
        Text(subtitle,
            style: Theme.of(context).textTheme.bodySmall?.copyWith(
                color: cs.onSurface.withValues(alpha: 0.65))),
      ],
    );
  }
}

class _DeadlineBanner extends StatelessWidget {
  final List<Fixture> fixtures;
  const _DeadlineBanner({required this.fixtures});

  @override
  Widget build(BuildContext context) {
    final now = DateTime.now();
    final upcoming = fixtures
        .where((f) => !f.isPlayed && f.kickoff.isAfter(now))
        .toList()
      ..sort((a, b) => a.kickoff.compareTo(b.kickoff));

    if (upcoming.isEmpty) return const SizedBox.shrink();

    final deadline = upcoming.first.kickoff;
    final diff = deadline.difference(now);
    final deadlineStr =
        DateFormat("EEE d MMM · HH:mm", 'es_CL').format(deadline);
    final deadlineCap =
        deadlineStr[0].toUpperCase() + deadlineStr.substring(1);

    final isUrgent = diff.inHours < 24;
    final color = isUrgent ? const Color(0xFFF97316) : const Color(0xFF60A5FA);

    String timeLeft;
    if (diff.inDays >= 1) {
      timeLeft = '${diff.inDays}d ${diff.inHours % 24}h restantes';
    } else if (diff.inHours >= 1) {
      timeLeft = '${diff.inHours}h ${diff.inMinutes % 60}m restantes';
    } else {
      timeLeft = '${diff.inMinutes}m restantes';
    }

    return Container(
      padding: const EdgeInsets.fromLTRB(14, 10, 14, 10),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.07),
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: color.withValues(alpha: 0.22)),
      ),
      child: Row(
        children: [
          Icon(Icons.lock_clock_rounded, size: 18, color: color),
          const SizedBox(width: 10),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  'Cierre de transferencias',
                  style: TextStyle(
                    color: color,
                    fontSize: 12,
                    fontWeight: FontWeight.w800,
                  ),
                ),
                const SizedBox(height: 2),
                Text(
                  deadlineCap,
                  style: TextStyle(
                    color: Colors.white.withValues(alpha: 0.70),
                    fontSize: 12,
                  ),
                ),
              ],
            ),
          ),
          Text(
            timeLeft,
            style: TextStyle(
              color: color.withValues(alpha: 0.85),
              fontSize: 11.5,
              fontWeight: FontWeight.w700,
            ),
          ),
        ],
      ),
    );
  }
}

class _NextFixtureCard extends StatelessWidget {
  final List<Fixture> fixtures;
  const _NextFixtureCard({required this.fixtures});

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    final next = fixtures.where((f) => !f.isPlayed).toList()
      ..sort((a, b) => a.kickoff.compareTo(b.kickoff));
    final f = next.isEmpty ? null : next.first;

    return _GlassCard(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: f == null
            ? Text('No hay partidos próximos.',
                style: Theme.of(context).textTheme.bodyMedium)
            : Row(
                children: [
                  _TeamBadge(team: f.home),
                  const SizedBox(width: 10),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          '${f.home.name} vs ${f.away.name}',
                          style: Theme.of(context)
                              .textTheme
                              .titleMedium
                              ?.copyWith(fontWeight: FontWeight.w800),
                        ),
                        const SizedBox(height: 4),
                        Text(
                          DateFormat('EEE d MMM · HH:mm', 'es_CL')
                              .format(f.kickoff),
                          style: Theme.of(context)
                              .textTheme
                              .bodySmall
                              ?.copyWith(
                                  color: cs.onSurface
                                      .withValues(alpha: 0.65)),
                        ),
                      ],
                    ),
                  ),
                  const SizedBox(width: 10),
                  _TeamBadge(team: f.away),
                ],
              ),
      ),
    );
  }
}

class _StandingsPreview extends StatelessWidget {
  final List<StandingRow> rows;
  const _StandingsPreview({required this.rows});

  @override
  Widget build(BuildContext context) {
    final list = rows.take(6).toList();
    if (list.isEmpty) {
      return const _GlassCard(
        child: Padding(
          padding: EdgeInsets.all(16),
          child: Text('Aún no hay tabla disponible.'),
        ),
      );
    }
    return _GlassCard(
      child: Column(
        children: [
          for (int i = 0; i < list.length; i++) ...[
            _StandingRowTile(pos: i + 1, row: list[i]),
            if (i != list.length - 1) const Divider(height: 1),
          ],
        ],
      ),
    );
  }
}

class _StandingRowTile extends StatelessWidget {
  final int pos;
  final StandingRow row;
  const _StandingRowTile({required this.pos, required this.row});

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    return Padding(
      padding: const EdgeInsets.fromLTRB(14, 10, 14, 10),
      child: Row(
        children: [
          SizedBox(
            width: 22,
            child: Text('$pos',
                style: Theme.of(context).textTheme.labelLarge?.copyWith(
                      color: cs.onSurface.withValues(alpha: 0.75),
                      fontWeight: FontWeight.w900,
                    )),
          ),
          const SizedBox(width: 10),
          _TeamBadge(team: row.team, size: 28),
          const SizedBox(width: 10),
          Expanded(
            child: Text(row.team.name,
                style: Theme.of(context)
                    .textTheme
                    .bodyMedium
                    ?.copyWith(fontWeight: FontWeight.w700),
                overflow: TextOverflow.ellipsis),
          ),
          const SizedBox(width: 10),
          Text('${row.points} pts',
              style: Theme.of(context)
                  .textTheme
                  .labelLarge
                  ?.copyWith(fontWeight: FontWeight.w900)),
        ],
      ),
    );
  }
}

class _TopPlayers extends StatelessWidget {
  final List<Player> players;
  const _TopPlayers({required this.players});

  @override
  Widget build(BuildContext context) {
    // Los más "en forma": mayor aumento de precio en las últimas 5 fechas.
    final list = players
        .where((p) => (p.priceChange5 ?? 0) > 0)
        .toList()
      ..sort((a, b) => (b.priceChange5 ?? 0).compareTo(a.priceChange5 ?? 0));
    final top = list.take(5).toList();

    if (top.isEmpty) {
      return const _GlassCard(
        child: Padding(
          padding: EdgeInsets.all(16),
          child: Text('Aún no hay variaciones de precio para mostrar.'),
        ),
      );
    }
    return _GlassCard(
      child: Column(
        children: [
          for (int i = 0; i < top.length; i++) ...[
            _PlayerTile(p: top[i]),
            if (i != top.length - 1) const Divider(height: 1),
          ],
        ],
      ),
    );
  }
}

class _PlayerTile extends StatelessWidget {
  final Player p;
  const _PlayerTile({required this.p});

  String _pos(PlayerPosition pos) {
    switch (pos) {
      case PlayerPosition.arquero:
        return 'ARQ';
      case PlayerPosition.defensa:
        return 'DEF';
      case PlayerPosition.volante:
        return 'VOL';
      case PlayerPosition.delantero:
        return 'DEL';
    }
  }

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    return Padding(
      padding: const EdgeInsets.fromLTRB(14, 10, 14, 10),
      child: Row(
        children: [
          _TeamBadge(team: p.team, size: 28),
          const SizedBox(width: 10),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(p.name,
                    style: Theme.of(context)
                        .textTheme
                        .bodyMedium
                        ?.copyWith(fontWeight: FontWeight.w800),
                    overflow: TextOverflow.ellipsis),
                const SizedBox(height: 2),
                Text(
                  '${p.team.shortName} · ${_pos(p.position)} · \$${p.price.toStringAsFixed(2)}M',
                  style: Theme.of(context).textTheme.bodySmall?.copyWith(
                      color: cs.onSurface.withValues(alpha: 0.65)),
                ),
              ],
            ),
          ),
          const SizedBox(width: 10),
          Text(_deltaLabel(p.priceChange5),
              style: Theme.of(context).textTheme.titleSmall?.copyWith(
                    fontWeight: FontWeight.w900,
                    color: cs.primary,
                  )),
        ],
      ),
    );
  }

  /// Variación de precio (en millones) → etiqueta corta: "+150K" o "+1.05M".
  String _deltaLabel(double? deltaM) {
    final d = deltaM ?? 0;
    final sign = d > 0 ? '+' : (d < 0 ? '−' : '');
    final a = d.abs();
    if (a >= 1.0) return '$sign\$${a.toStringAsFixed(2)}M';
    return '$sign\$${(a * 1000).round()}K';
  }
}

class _TeamBadge extends StatelessWidget {
  final Team team;
  final double size;
  const _TeamBadge({required this.team, this.size = 34});

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    final logo = team.logoUrl;
    return Container(
      width: size,
      height: size,
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(12),
        color: cs.surfaceContainerHighest.withValues(alpha: 0.6),
        border: Border.all(color: cs.outline.withValues(alpha: 0.7)),
      ),
      child: ClipRRect(
        borderRadius: BorderRadius.circular(12),
        child: logo == null || logo.trim().isEmpty
            ? Center(
                child: Text(team.shortName,
                    style: Theme.of(context)
                        .textTheme
                        .labelSmall
                        ?.copyWith(fontWeight: FontWeight.w900)))
            : Image.network(logo,
                fit: BoxFit.contain,
                errorBuilder: (_, __, ___) => Center(
                    child: Text(team.shortName,
                        style: Theme.of(context)
                            .textTheme
                            .labelSmall
                            ?.copyWith(fontWeight: FontWeight.w900)))),
      ),
    );
  }
}
