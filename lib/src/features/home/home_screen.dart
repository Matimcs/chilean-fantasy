import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../app/router.dart';
import '../../design/tokens.dart';
import '../../domain/models.dart';
import '../../services/api_client.dart';
import '../../services/auth_service.dart';
import '../../state/fantasy_controller.dart';
import '../../widgets/glass_card.dart';
import '../../widgets/team_crest.dart';

class HomeScreen extends StatefulWidget {
  const HomeScreen({super.key});

  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> {
  List<Map<String, dynamic>> _myLeagues = [];
  bool _loadingLeagues = true;

  @override
  void initState() {
    super.initState();
    _loadLeagues();
  }

  Future<void> _loadLeagues() async {
    setState(() => _loadingLeagues = true);
    try {
      final data = await ApiClient.instance.get('/v1/leagues');
      final list = data['leagues'] as List<dynamic>? ?? [];
      if (mounted) {
        setState(() {
          _myLeagues = list.cast<Map<String, dynamic>>();
          _loadingLeagues = false;
        });
      }
    } catch (_) {
      if (mounted) setState(() => _loadingLeagues = false);
    }
  }

  Future<void> _refresh() async {
    await Future.wait([
      _loadLeagues(),
      context.read<FantasyController>().loadInitial(),
    ]);
  }

  @override
  Widget build(BuildContext context) {
    final c = context.watch<FantasyController>();

    return RefreshIndicator(
      color: FLC.green,
      onRefresh: _refresh,
      child: ListView(
        padding: const EdgeInsets.fromLTRB(16, 4, 16, 32),
        children: [
          _GreetingHeader(),
          const SizedBox(height: 18),
          _GameweekStrip(),
          const SizedBox(height: 22),

          // ── Mis ligas ──────────────────────
          _SectionHeader(
            title: 'Mis ligas',
            actionLabel: _myLeagues.isNotEmpty ? 'Ver todas' : null,
            onAction: () => Navigator.of(context).pushNamed(AppRoutes.addLeague),
          ),
          const SizedBox(height: 10),
          _MyLeaguesSection(loading: _loadingLeagues, leagues: _myLeagues),
          const SizedBox(height: 22),

          // ── Ad banner ──────────────────────
          _AdBanner(),
          const SizedBox(height: 22),

          // ── Ligas recomendadas ─────────────
          _SectionHeader(title: 'Ligas recomendadas', chip: 'Próximamente'),
          const SizedBox(height: 10),
          _ComingSoonCard(),
          const SizedBox(height: 22),

          // ── Tabla actual ───────────────────
          _SectionHeader(
            title: 'Tabla actual',
            actionLabel: 'Ver tabla',
            onAction: () => Navigator.of(context).pushNamed(AppRoutes.calendario),
          ),
          const SizedBox(height: 10),
          _StandingsPreview(
            standings: c.standings,
            loading: c.isLoading && c.standings.isEmpty,
          ),
          const SizedBox(height: 22),

          // ── Próxima fecha ──────────────────
          if (c.fixtures.isNotEmpty) ...[
            _SectionHeader(
              title: 'Próxima fecha',
              actionLabel: 'Calendario',
              onAction: () => Navigator.of(context).pushNamed(AppRoutes.calendario),
            ),
            const SizedBox(height: 10),
            _NextMatches(fixtures: c.fixtures),
            const SizedBox(height: 22),
          ],

          // ── Quick actions ──────────────────
          Row(
            children: [
              Expanded(
                child: _QuickAction(
                  label: '11 Ideal',
                  sub: 'Ver formación',
                  icon: Icons.sports_soccer_outlined,
                  color: FLC.green,
                  onTap: () {},
                ),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: _QuickAction(
                  label: 'Mercado',
                  sub: 'Fichar jugadores',
                  icon: Icons.storefront_outlined,
                  color: FLC.blue,
                  onTap: () {},
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }
}

// ─────────────────────────────────────────────
// Greeting
// ─────────────────────────────────────────────

class _GreetingHeader extends StatelessWidget {
  @override
  Widget build(BuildContext context) {
    final hour = DateTime.now().hour;
    final greet = hour < 6
        ? 'Buenas noches'
        : hour < 13
            ? 'Buenos días'
            : hour < 20
                ? 'Buenas tardes'
                : 'Buenas noches';

    final user = AuthService.instance.currentUser;
    final rawName = user?.userMetadata?['full_name'] as String? ??
        user?.userMetadata?['name'] as String? ??
        user?.email?.split('@').first ??
        '';
    final firstName = rawName.split(' ').first;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          '$greet${firstName.isNotEmpty ? ',' : ''}',
          style: const TextStyle(
            color: FLC.textSecondary,
            fontSize: 14,
            fontWeight: FontWeight.w500,
          ),
        ),
        if (firstName.isNotEmpty)
          Text(
            firstName,
            style: const TextStyle(
              color: Colors.white,
              fontSize: 28,
              fontWeight: FontWeight.w800,
              letterSpacing: -0.8,
              height: 1.1,
            ),
          ),
        const SizedBox(height: 6),
        Row(
          children: [
            Container(
              width: 6,
              height: 6,
              decoration: BoxDecoration(
                shape: BoxShape.circle,
                color: FLC.green,
                boxShadow: [BoxShadow(color: FLC.green.withValues(alpha: 0.6), blurRadius: 6)],
              ),
            ),
            const SizedBox(width: 6),
            const Text(
              'Temporada 2026',
              style: TextStyle(color: FLC.textSecondary, fontSize: 12.5),
            ),
            const Text(
              ' · ',
              style: TextStyle(color: FLC.textMuted, fontSize: 12.5),
            ),
            const Text(
              'Primera División',
              style: TextStyle(color: FLC.textSecondary, fontSize: 12.5),
            ),
          ],
        ),
      ],
    );
  }
}

// ─────────────────────────────────────────────
// Gameweek strip
// ─────────────────────────────────────────────

class _GameweekStrip extends StatelessWidget {
  @override
  Widget build(BuildContext context) {
    return GlassCard(
      padding: EdgeInsets.zero,
      child: Container(
        decoration: BoxDecoration(
          borderRadius: BorderRadius.circular(FLC.r22),
          gradient: const RadialGradient(
            center: Alignment(-0.8, -0.8),
            radius: 1.6,
            colors: [Color(0x2E1FD672), Colors.transparent],
          ),
        ),
        padding: const EdgeInsets.all(16),
        child: Row(
          children: [
            Container(
              width: 50,
              height: 50,
              decoration: BoxDecoration(
                borderRadius: BorderRadius.circular(14),
                color: FLC.green.withValues(alpha: 0.10),
                border: Border.all(color: FLC.green.withValues(alpha: 0.25)),
              ),
              child: const Icon(Icons.sports, color: FLC.green, size: 26),
            ),
            const SizedBox(width: 14),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Text(
                    'PRÓXIMA FECHA',
                    style: TextStyle(
                      fontSize: 10.5,
                      fontWeight: FontWeight.w800,
                      letterSpacing: 1.2,
                      color: FLC.textMuted,
                    ),
                  ),
                  const SizedBox(height: 4),
                  Row(
                    children: [
                      _CountUnit(value: '02', label: 'd'),
                      const SizedBox(width: 8),
                      _CountUnit(value: '14', label: 'h'),
                      const SizedBox(width: 8),
                      _CountUnit(value: '37', label: 'm'),
                    ],
                  ),
                ],
              ),
            ),
            Container(
              width: 34,
              height: 34,
              decoration: BoxDecoration(
                borderRadius: BorderRadius.circular(10),
                color: Colors.white.withValues(alpha: 0.06),
                border: Border.all(color: Colors.white.withValues(alpha: 0.10)),
              ),
              child: const Icon(Icons.arrow_forward_rounded,
                  size: 16, color: Colors.white),
            ),
          ],
        ),
      ),
    );
  }
}

class _CountUnit extends StatelessWidget {
  final String value;
  final String label;
  const _CountUnit({required this.value, required this.label});

  @override
  Widget build(BuildContext context) {
    return Row(
      crossAxisAlignment: CrossAxisAlignment.baseline,
      textBaseline: TextBaseline.alphabetic,
      children: [
        Text(
          value,
          style: const TextStyle(
            fontSize: 22,
            fontWeight: FontWeight.w800,
            color: Colors.white,
            letterSpacing: -0.8,
          ),
        ),
        const SizedBox(width: 2),
        Text(
          label,
          style: const TextStyle(
            fontSize: 11,
            fontWeight: FontWeight.w600,
            color: FLC.textMuted,
          ),
        ),
      ],
    );
  }
}

// ─────────────────────────────────────────────
// Section header
// ─────────────────────────────────────────────

class _SectionHeader extends StatelessWidget {
  final String title;
  final String? actionLabel;
  final VoidCallback? onAction;
  final String? chip;

  const _SectionHeader({
    required this.title,
    this.actionLabel,
    this.onAction,
    this.chip,
  });

  @override
  Widget build(BuildContext context) {
    return Row(
      crossAxisAlignment: CrossAxisAlignment.center,
      children: [
        Text(
          title,
          style: const TextStyle(
            color: Colors.white,
            fontSize: 16,
            fontWeight: FontWeight.w700,
            letterSpacing: -0.2,
          ),
        ),
        if (chip != null) ...[
          const SizedBox(width: 8),
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
            decoration: BoxDecoration(
              color: FLC.green.withValues(alpha: 0.10),
              borderRadius: BorderRadius.circular(999),
              border: Border.all(color: FLC.green.withValues(alpha: 0.25)),
            ),
            child: Text(
              chip!.toUpperCase(),
              style: const TextStyle(
                color: FLC.green,
                fontSize: 10,
                fontWeight: FontWeight.w800,
                letterSpacing: 0.6,
              ),
            ),
          ),
        ],
        const Spacer(),
        if (actionLabel != null && onAction != null)
          GestureDetector(
            onTap: onAction,
            child: Row(
              children: [
                Text(
                  actionLabel!,
                  style: const TextStyle(
                    color: FLC.textSecondary,
                    fontSize: 12.5,
                    fontWeight: FontWeight.w600,
                  ),
                ),
                const SizedBox(width: 2),
                const Icon(Icons.chevron_right_rounded,
                    size: 16, color: FLC.textSecondary),
              ],
            ),
          ),
      ],
    );
  }
}

// ─────────────────────────────────────────────
// Mis ligas
// ─────────────────────────────────────────────

class _MyLeaguesSection extends StatelessWidget {
  final bool loading;
  final List<Map<String, dynamic>> leagues;

  const _MyLeaguesSection({required this.loading, required this.leagues});

  @override
  Widget build(BuildContext context) {
    if (loading) {
      return const SizedBox(
        height: 80,
        child: Center(child: CircularProgressIndicator(color: FLC.green, strokeWidth: 2)),
      );
    }
    if (leagues.isEmpty) return _EmptyLeagues();

    return Column(
      children: leagues.take(3).map((l) => _LeagueCard(league: l)).toList(),
    );
  }
}

class _EmptyLeagues extends StatelessWidget {
  @override
  Widget build(BuildContext context) {
    return GlassCard(
      padding: const EdgeInsets.fromLTRB(18, 20, 18, 18),
      child: Column(
        children: [
          Container(
            width: 56,
            height: 56,
            decoration: BoxDecoration(
              borderRadius: BorderRadius.circular(18),
              gradient: RadialGradient(colors: [
                FLC.green.withValues(alpha: 0.35),
                FLC.green.withValues(alpha: 0.05),
              ]),
              border: Border.all(color: FLC.green.withValues(alpha: 0.2)),
            ),
            child: const Icon(Icons.emoji_events_outlined, color: FLC.green, size: 28),
          ),
          const SizedBox(height: 14),
          const Text(
            'Aún no estás en ninguna liga',
            style: TextStyle(
                color: Colors.white, fontWeight: FontWeight.w700, fontSize: 15),
            textAlign: TextAlign.center,
          ),
          const SizedBox(height: 4),
          const Text(
            'Crea una o únete a una liga con amigos',
            style: TextStyle(color: FLC.textSecondary, fontSize: 13),
            textAlign: TextAlign.center,
          ),
          const SizedBox(height: 18),
          Row(
            children: [
              Expanded(
                child: FilledButton.icon(
                  icon: const Icon(Icons.add, size: 16),
                  label: const Text('Crear liga'),
                  onPressed: () {},
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: OutlinedButton.icon(
                  icon: const Icon(Icons.group_add_outlined, size: 16),
                  label: const Text('Unirse'),
                  onPressed: () {},
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }
}

class _LeagueCard extends StatelessWidget {
  final Map<String, dynamic> league;
  const _LeagueCard({required this.league});

  @override
  Widget build(BuildContext context) {
    final name = league['name'] as String? ?? 'Liga';
    return Padding(
      padding: const EdgeInsets.only(bottom: 10),
      child: GlassCard(
        padding: const EdgeInsets.all(14),
        child: Row(
          children: [
            Container(
              width: 44,
              height: 44,
              decoration: BoxDecoration(
                borderRadius: BorderRadius.circular(12),
                gradient: LinearGradient(colors: [
                  FLC.green.withValues(alpha: 0.30),
                  FLC.green.withValues(alpha: 0.08),
                ]),
                border: Border.all(color: FLC.green.withValues(alpha: 0.3)),
              ),
              child: const Icon(Icons.emoji_events_outlined, color: FLC.green, size: 20),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(name,
                      style: const TextStyle(
                          color: Colors.white,
                          fontWeight: FontWeight.w700,
                          fontSize: 14.5)),
                  const SizedBox(height: 2),
                  const Text('Mi liga',
                      style: TextStyle(color: FLC.textMuted, fontSize: 12)),
                ],
              ),
            ),
            const Icon(Icons.chevron_right_rounded, color: FLC.textMuted, size: 20),
          ],
        ),
      ),
    );
  }
}

// ─────────────────────────────────────────────
// Ad banner
// ─────────────────────────────────────────────

class _AdBanner extends StatelessWidget {
  @override
  Widget build(BuildContext context) {
    return Container(
      height: 80,
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(FLC.r18),
        border: Border.all(
          color: Colors.white.withValues(alpha: 0.08),
          style: BorderStyle.solid,
        ),
        gradient: LinearGradient(
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
          colors: [
            Colors.white.withValues(alpha: 0.025),
            Colors.white.withValues(alpha: 0.012),
          ],
          stops: const [0, 1],
        ),
      ),
      alignment: Alignment.center,
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          const Text(
            'PUBLICIDAD',
            style: TextStyle(
              fontSize: 9.5,
              fontWeight: FontWeight.w800,
              letterSpacing: 1.4,
              color: FLC.textMuted,
            ),
          ),
          const SizedBox(height: 3),
          Text(
            '320×80 · banner del sponsor',
            style: TextStyle(
              fontSize: 11,
              color: FLC.textSecondary.withValues(alpha: 0.5),
              fontFamily: 'monospace',
            ),
          ),
        ],
      ),
    );
  }
}

// ─────────────────────────────────────────────
// Coming soon card
// ─────────────────────────────────────────────

class _ComingSoonCard extends StatelessWidget {
  @override
  Widget build(BuildContext context) {
    return GlassCard(
      child: Row(
        children: [
          Container(
            width: 44,
            height: 44,
            decoration: BoxDecoration(
              borderRadius: BorderRadius.circular(12),
              color: FLC.blue.withValues(alpha: 0.10),
              border: Border.all(color: FLC.blue.withValues(alpha: 0.25)),
            ),
            child: const Icon(Icons.explore_outlined, color: FLC.blue, size: 22),
          ),
          const SizedBox(width: 14),
          const Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text('Próximamente',
                    style: TextStyle(
                        color: Colors.white,
                        fontWeight: FontWeight.w700,
                        fontSize: 14.5)),
                SizedBox(height: 4),
                Text(
                  'Podrás unirte a ligas públicas y competir contra otros fanáticos.',
                  style: TextStyle(
                      color: FLC.textSecondary, fontSize: 12.5, height: 1.4),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

// ─────────────────────────────────────────────
// Standings preview
// ─────────────────────────────────────────────

class _StandingsPreview extends StatelessWidget {
  final List<StandingRow> standings;
  final bool loading;
  const _StandingsPreview({required this.standings, required this.loading});

  @override
  Widget build(BuildContext context) {
    if (loading) {
      return const SizedBox(
        height: 60,
        child: Center(child: CircularProgressIndicator(color: FLC.green, strokeWidth: 2)),
      );
    }
    if (standings.isEmpty) {
      return GlassCard(
        padding: const EdgeInsets.all(20),
        child: const Center(
          child: Text('Sin datos de tabla', style: TextStyle(color: FLC.textMuted)),
        ),
      );
    }

    final top5 = standings.take(5).toList();

    return GlassCard(
      padding: EdgeInsets.zero,
      child: Column(
        children: [
          // Cabecera
          Padding(
            padding: const EdgeInsets.fromLTRB(14, 10, 14, 8),
            child: Row(
              children: [
                const SizedBox(
                  width: 26,
                  child: Text('#',
                      style: TextStyle(
                          fontSize: 10.5,
                          fontWeight: FontWeight.w800,
                          letterSpacing: 0.8,
                          color: FLC.textMuted)),
                ),
                const Expanded(
                  child: Text('EQUIPO',
                      style: TextStyle(
                          fontSize: 10.5,
                          fontWeight: FontWeight.w800,
                          letterSpacing: 0.8,
                          color: FLC.textMuted)),
                ),
                for (final col in ['PJ', 'DG', 'PTS'])
                  SizedBox(
                    width: 32,
                    child: Text(
                      col,
                      textAlign: TextAlign.center,
                      style: TextStyle(
                        fontSize: 10.5,
                        fontWeight: FontWeight.w800,
                        letterSpacing: 0.8,
                        color: col == 'PTS' ? FLC.green : FLC.textMuted,
                      ),
                    ),
                  ),
              ],
            ),
          ),
          for (int i = 0; i < top5.length; i++) ...[
            Container(height: 1, color: Colors.white.withValues(alpha: 0.05)),
            _StandingRow(rank: i + 1, row: top5[i]),
          ],
        ],
      ),
    );
  }
}

class _StandingRow extends StatelessWidget {
  final int rank;
  final StandingRow row;
  const _StandingRow({required this.rank, required this.row});

  @override
  Widget build(BuildContext context) {
    final isLeader = rank == 1;
    final dg = row.goalsFor - row.goalsAgainst;

    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
      decoration: BoxDecoration(
        gradient: isLeader
            ? LinearGradient(colors: [
                FLC.green.withValues(alpha: 0.06),
                Colors.transparent,
              ])
            : null,
      ),
      child: Row(
        children: [
          SizedBox(
            width: 26,
            child: Text(
              '$rank',
              style: TextStyle(
                fontSize: 13,
                fontWeight: FontWeight.w700,
                color: isLeader ? FLC.green : FLC.textSecondary,
              ),
            ),
          ),
          Expanded(
            child: Row(
              children: [
                TeamCrest(team: row.team, size: 22),
                const SizedBox(width: 9),
                Expanded(
                  child: Text(
                    row.team.name,
                    style: const TextStyle(
                        color: Colors.white,
                        fontSize: 13,
                        fontWeight: FontWeight.w600),
                    overflow: TextOverflow.ellipsis,
                  ),
                ),
              ],
            ),
          ),
          SizedBox(
            width: 32,
            child: Text('${row.played}',
                textAlign: TextAlign.center,
                style: const TextStyle(
                    color: FLC.textSecondary,
                    fontSize: 12.5,
                    fontWeight: FontWeight.w500)),
          ),
          SizedBox(
            width: 32,
            child: Text(
              dg > 0 ? '+$dg' : '$dg',
              textAlign: TextAlign.center,
              style: TextStyle(
                color: dg > 0
                    ? FLC.green.withValues(alpha: 0.85)
                    : dg < 0
                        ? FLC.red.withValues(alpha: 0.85)
                        : FLC.textSecondary,
                fontSize: 12.5,
                fontWeight: FontWeight.w500,
              ),
            ),
          ),
          SizedBox(
            width: 32,
            child: Text('${row.points}',
                textAlign: TextAlign.center,
                style: const TextStyle(
                    color: Colors.white,
                    fontSize: 13.5,
                    fontWeight: FontWeight.w700)),
          ),
        ],
      ),
    );
  }
}

// ─────────────────────────────────────────────
// Próxima fecha (horizontal scroll)
// ─────────────────────────────────────────────

class _NextMatches extends StatelessWidget {
  final List<Fixture> fixtures;
  const _NextMatches({required this.fixtures});

  @override
  Widget build(BuildContext context) {
    final upcoming = fixtures.where((f) => !f.isPlayed).take(4).toList();
    if (upcoming.isEmpty) return const SizedBox.shrink();

    return SizedBox(
      height: 118,
      child: ListView.separated(
        scrollDirection: Axis.horizontal,
        itemCount: upcoming.length,
        separatorBuilder: (_, __) => const SizedBox(width: 10),
        itemBuilder: (_, i) => _MatchCard(fixture: upcoming[i]),
      ),
    );
  }
}

class _MatchCard extends StatelessWidget {
  final Fixture fixture;
  const _MatchCard({required this.fixture});

  @override
  Widget build(BuildContext context) {
    return SizedBox(
      width: 200,
      child: GlassCard(
        padding: const EdgeInsets.all(14),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              'Fecha ${fixture.round}',
              style: const TextStyle(
                fontSize: 10.5,
                fontWeight: FontWeight.w700,
                letterSpacing: 0.8,
                color: FLC.textMuted,
              ),
            ),
            const SizedBox(height: 10),
            Row(
              children: [
                Expanded(
                  child: Column(
                    children: [
                      TeamCrest(team: fixture.home, size: 32),
                      const SizedBox(height: 6),
                      Text(
                        fixture.home.shortName ?? fixture.home.name,
                        style: const TextStyle(
                            fontSize: 11,
                            color: FLC.textSecondary,
                            fontWeight: FontWeight.w600),
                      ),
                    ],
                  ),
                ),
                const Text(
                  'VS',
                  style: TextStyle(
                    fontSize: 11,
                    color: FLC.textMuted,
                    fontWeight: FontWeight.w700,
                    letterSpacing: 1.2,
                  ),
                ),
                Expanded(
                  child: Column(
                    children: [
                      TeamCrest(team: fixture.away, size: 32),
                      const SizedBox(height: 6),
                      Text(
                        fixture.away.shortName ?? fixture.away.name,
                        style: const TextStyle(
                            fontSize: 11,
                            color: FLC.textSecondary,
                            fontWeight: FontWeight.w600),
                      ),
                    ],
                  ),
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }
}

// ─────────────────────────────────────────────
// Quick action
// ─────────────────────────────────────────────

class _QuickAction extends StatelessWidget {
  final String label;
  final String sub;
  final IconData icon;
  final Color color;
  final VoidCallback onTap;

  const _QuickAction({
    required this.label,
    required this.sub,
    required this.icon,
    required this.color,
    required this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    return GestureDetector(
      onTap: onTap,
      child: Container(
        padding: const EdgeInsets.all(14),
        decoration: BoxDecoration(
          borderRadius: BorderRadius.circular(FLC.r16),
          gradient: LinearGradient(
            begin: Alignment.topLeft,
            end: Alignment.bottomRight,
            colors: [
              color.withValues(alpha: 0.14),
              color.withValues(alpha: 0.04),
            ],
          ),
          border: Border.all(color: color.withValues(alpha: 0.25)),
        ),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Container(
              width: 36,
              height: 36,
              decoration: BoxDecoration(
                borderRadius: BorderRadius.circular(10),
                color: color.withValues(alpha: 0.15),
              ),
              child: Icon(icon, color: color, size: 20),
            ),
            const SizedBox(width: 10),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(label,
                      style: const TextStyle(
                          color: Colors.white,
                          fontWeight: FontWeight.w700,
                          fontSize: 13.5)),
                  const SizedBox(height: 2),
                  Text(sub,
                      style: const TextStyle(
                          color: FLC.textSecondary, fontSize: 11.5)),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}
