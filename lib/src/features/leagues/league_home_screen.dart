import 'dart:ui';

import 'package:flutter/material.dart';
import 'package:intl/intl.dart';
import 'package:provider/provider.dart';

import '../../app/router.dart';
import '../../domain/models.dart';
import '../../state/fantasy_controller.dart';

class LeagueHomeScreen extends StatelessWidget {
  const LeagueHomeScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final c = context.watch<FantasyController>();
    final cs = Theme.of(context).colorScheme;

    return Scaffold(
      body: Stack(
        children: [
          const _Background(),
          SafeArea(
            child: RefreshIndicator(
              onRefresh: c.loadInitial,
              child: ListView(
                padding: const EdgeInsets.fromLTRB(20, 14, 20, 20),
                children: [
                  Row(
                    children: [
                      _BackButton(),
                      const SizedBox(width: 12),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              'Mi Liga',
                              style: Theme.of(context).textTheme.titleLarge?.copyWith(
                                    fontWeight: FontWeight.w900,
                                  ),
                            ),
                            Text(
                              'Panel principal',
                              style: Theme.of(context).textTheme.bodySmall?.copyWith(
                                    color: cs.onSurface.withValues(alpha: 0.65),
                                  ),
                            ),
                          ],
                        ),
                      ),
                      _SeasonPill(text: 'Temporada 2026'),
                    ],
                  ),
                  const SizedBox(height: 16),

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
                              border: Border.all(color: cs.primary.withValues(alpha: 0.35)),
                            ),
                            child: Icon(Icons.person_rounded, color: cs.primary),
                          ),
                          const SizedBox(width: 12),
                          Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(
                                  'Player Name',
                                  style: Theme.of(context).textTheme.titleMedium?.copyWith(
                                        fontWeight: FontWeight.w900,
                                      ),
                                ),
                                const SizedBox(height: 2),
                                Text(
                                  'Manager · Primera División Chile',
                                  style: Theme.of(context).textTheme.bodySmall?.copyWith(
                                        color: cs.onSurface.withValues(alpha: 0.65),
                                      ),
                                ),
                              ],
                            ),
                          ),
                          _StatPill(
                            label: 'Puntos',
                            value: '${c.myPoints}',
                          ),
                        ],
                      ),
                    ),
                  ),

                  const SizedBox(height: 12),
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
                  _SectionTitle(
                    title: 'Próximo partido',
                    subtitle: 'Planifica tus cambios antes del cierre',
                  ),
                  const SizedBox(height: 10),
                  _NextFixtureCard(fixtures: c.fixtures),

                  const SizedBox(height: 14),
                  _SectionTitle(
                    title: 'Tabla (Top 6)',
                    subtitle: 'Posiciones actuales de la liga',
                  ),
                  const SizedBox(height: 10),
                  _StandingsPreview(rows: c.standings),

                  const SizedBox(height: 14),
                  _SectionTitle(
                    title: 'Jugadores destacados',
                    subtitle: 'Los mejores por puntos (datos oficiales si están habilitados)',
                  ),
                  const SizedBox(height: 10),
                  _TopPlayers(players: c.players),

                  if (c.isLoading && c.players.isEmpty) ...[
                    const SizedBox(height: 24),
                    const Center(child: CircularProgressIndicator()),
                  ],
                  if (c.errorMessage != null) ...[
                    const SizedBox(height: 16),
                    Text(
                      c.errorMessage!,
                      textAlign: TextAlign.center,
                      style: Theme.of(context).textTheme.bodySmall?.copyWith(
                            color: cs.error,
                          ),
                    ),
                  ],
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }
}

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
          colors: [
            Color(0xFF060814),
            Color(0xFF050A10),
            Color(0xFF04070B),
          ],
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
            child: _GlowOrb(color: Color(0xFF60A5FA), size: 280, opacity: 0.10),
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
  const _GlowOrb({
    required this.color,
    required this.size,
    required this.opacity,
  });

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
  bool shouldRepaint(covariant _GridPainter oldDelegate) =>
      oldDelegate.color != color;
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
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(999),
        color: cs.surfaceContainerHighest.withValues(alpha: 0.55),
        border: Border.all(color: cs.outline.withValues(alpha: 0.7)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.end,
        children: [
          Text(
            label,
            style: Theme.of(context).textTheme.labelSmall?.copyWith(
                  color: cs.onSurface.withValues(alpha: 0.6),
                  fontWeight: FontWeight.w700,
                ),
          ),
          Text(
            value,
            style: Theme.of(context).textTheme.titleSmall?.copyWith(
                  fontWeight: FontWeight.w900,
                ),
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
            onTap: onMiEquipo,
          ),
        ),
        const SizedBox(width: 10),
        Expanded(
          child: _QuickAction(
            title: 'Mercado',
            icon: Icons.storefront_outlined,
            onTap: onMercado,
          ),
        ),
        const SizedBox(width: 10),
        Expanded(
          child: _QuickAction(
            title: 'Tabla',
            icon: Icons.leaderboard_outlined,
            onTap: onTabla,
          ),
        ),
        const SizedBox(width: 10),
        Expanded(
          child: _QuickAction(
            title: 'Fechas',
            icon: Icons.calendar_month_outlined,
            onTap: onCalendario,
          ),
        ),
      ],
    );
  }
}

class _QuickAction extends StatelessWidget {
  final String title;
  final IconData icon;
  final VoidCallback onTap;

  const _QuickAction({
    required this.title,
    required this.icon,
    required this.onTap,
  });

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
              Text(
                title,
                style: Theme.of(context).textTheme.labelMedium?.copyWith(
                      fontWeight: FontWeight.w800,
                    ),
              ),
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
        Text(
          title,
          style: Theme.of(context).textTheme.titleMedium?.copyWith(
                fontWeight: FontWeight.w900,
              ),
        ),
        const SizedBox(height: 4),
        Text(
          subtitle,
          style: Theme.of(context).textTheme.bodySmall?.copyWith(
                color: cs.onSurface.withValues(alpha: 0.65),
              ),
        ),
      ],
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
            ? Text(
                'No hay partidos próximos.',
                style: Theme.of(context).textTheme.bodyMedium,
              )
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
                          style: Theme.of(context).textTheme.titleMedium?.copyWith(
                                fontWeight: FontWeight.w800,
                              ),
                        ),
                        const SizedBox(height: 4),
                        Text(
                          DateFormat('EEE d MMM · HH:mm', 'es_CL').format(f.kickoff),
                          style: Theme.of(context).textTheme.bodySmall?.copyWith(
                                color: cs.onSurface.withValues(alpha: 0.65),
                              ),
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
            child: Text(
              '$pos',
              style: Theme.of(context).textTheme.labelLarge?.copyWith(
                    color: cs.onSurface.withValues(alpha: 0.75),
                    fontWeight: FontWeight.w900,
                  ),
            ),
          ),
          const SizedBox(width: 10),
          _TeamBadge(team: row.team, size: 28),
          const SizedBox(width: 10),
          Expanded(
            child: Text(
              row.team.name,
              style: Theme.of(context).textTheme.bodyMedium?.copyWith(
                    fontWeight: FontWeight.w700,
                  ),
              overflow: TextOverflow.ellipsis,
            ),
          ),
          const SizedBox(width: 10),
          Text(
            '${row.points} pts',
            style: Theme.of(context).textTheme.labelLarge?.copyWith(
                  fontWeight: FontWeight.w900,
                ),
          ),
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
    final list = List<Player>.from(players)
      ..sort((a, b) => b.points.compareTo(a.points));
    final top = list.take(5).toList();

    if (top.isEmpty) {
      return const _GlassCard(
        child: Padding(
          padding: EdgeInsets.all(16),
          child: Text('Aún no hay jugadores cargados.'),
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
                Text(
                  p.name,
                  style: Theme.of(context).textTheme.bodyMedium?.copyWith(
                        fontWeight: FontWeight.w800,
                      ),
                  overflow: TextOverflow.ellipsis,
                ),
                const SizedBox(height: 2),
                Text(
                  '${p.team.shortName} · ${_pos(p.position)} · \$${p.price.toStringAsFixed(2)}M',
                  style: Theme.of(context).textTheme.bodySmall?.copyWith(
                        color: cs.onSurface.withValues(alpha: 0.65),
                      ),
                ),
              ],
            ),
          ),
          const SizedBox(width: 10),
          Text(
            '${p.points}',
            style: Theme.of(context).textTheme.titleSmall?.copyWith(
                  fontWeight: FontWeight.w900,
                  color: cs.primary,
                ),
          ),
        ],
      ),
    );
  }

  String _pos(PlayerPosition p) {
    switch (p) {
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
                child: Text(
                  team.shortName,
                  style: Theme.of(context).textTheme.labelSmall?.copyWith(
                        fontWeight: FontWeight.w900,
                      ),
                ),
              )
            : Image.network(
                logo,
                fit: BoxFit.contain,
                errorBuilder: (_, __, ___) => Center(
                  child: Text(
                    team.shortName,
                    style: Theme.of(context).textTheme.labelSmall?.copyWith(
                          fontWeight: FontWeight.w900,
                        ),
                  ),
                ),
              ),
      ),
    );
  }
}

