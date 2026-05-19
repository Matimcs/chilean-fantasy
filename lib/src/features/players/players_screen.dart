import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../app/router.dart';
import '../../design/tokens.dart';
import '../../domain/models.dart';
import '../../state/fantasy_controller.dart';
import '../../widgets/pos_badge.dart';
import '../../widgets/team_crest.dart';
import 'player_detail_screen.dart';

// ── helpers ───────────────────────────────────────────────────────────────────

enum _Tab  { libre, varianzas }
enum _Sort { pts, price, trend }

String _posLabel(PlayerPosition p) {
  switch (p) {
    case PlayerPosition.arquero:   return 'ARQ';
    case PlayerPosition.defensa:   return 'DEF';
    case PlayerPosition.volante:   return 'VOL';
    case PlayerPosition.delantero: return 'DEL';
  }
}

Color _posOptColor(String opt) {
  switch (opt) {
    case 'ARQ': return FLC.posARQ;
    case 'DEF': return FLC.posDEF;
    case 'VOL': return FLC.posVOL;
    case 'DEL': return FLC.posDEL;
    default:    return FLC.textPrimary;
  }
}

Color _posPlayerColor(PlayerPosition p) {
  switch (p) {
    case PlayerPosition.arquero:   return FLC.posARQ;
    case PlayerPosition.defensa:   return FLC.posDEF;
    case PlayerPosition.volante:   return FLC.posVOL;
    case PlayerPosition.delantero: return FLC.posDEL;
  }
}

/// Deterministic fake variance from player id (no real data).
double _fakeChange(Player p) =>
    (p.id.hashCode % 21 - 10) * 0.25; // range -2.5 → +2.5

// ─────────────────────────────────────────────────────────────────────────────
// Screen
// ─────────────────────────────────────────────────────────────────────────────

class PlayersScreen extends StatefulWidget {
  const PlayersScreen({super.key});

  @override
  State<PlayersScreen> createState() => _PlayersScreenState();
}

class _PlayersScreenState extends State<PlayersScreen> {
  _Tab  _tab  = _Tab.libre;
  _Sort _sort = _Sort.pts;
  String _posFilter = 'TODOS';

  final _searchCtrl = TextEditingController();

  static const _posOptions = ['TODOS', 'ARQ', 'DEF', 'VOL', 'DEL'];

  @override
  void dispose() {
    _searchCtrl.dispose();
    super.dispose();
  }

  List<Player> _filter(List<Player> source) {
    final q = _searchCtrl.text.trim().toLowerCase();

    var list = source.where((p) {
      final matchPos = _posFilter == 'TODOS' || _posLabel(p.position) == _posFilter;
      final matchQ   = q.isEmpty
          || p.name.toLowerCase().contains(q)
          || p.team.name.toLowerCase().contains(q)
          || p.team.shortName.toLowerCase().contains(q);
      return matchPos && matchQ;
    }).toList();

    if (_tab == _Tab.varianzas) {
      list.sort((a, b) =>
          _fakeChange(b).abs().compareTo(_fakeChange(a).abs()));
    } else {
      list.sort((a, b) {
        switch (_sort) {
          case _Sort.pts:   return b.points.compareTo(a.points);
          case _Sort.price: return b.price.compareTo(a.price);
          case _Sort.trend: return _fakeChange(b).compareTo(_fakeChange(a));
        }
      });
    }
    return list;
  }

  @override
  Widget build(BuildContext context) {
    final c = context.watch<FantasyController>();

    if (c.isLoading && c.players.isEmpty) {
      return const Center(child: CircularProgressIndicator(color: FLC.green));
    }

    final source   = c.marketPlayers.isNotEmpty ? c.marketPlayers : c.players;
    final filtered = _filter(source);

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        // ── Fixed controls ──────────────────────────────────────────────────
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 4, 16, 0),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              _buildHeader(filtered.length),
              const SizedBox(height: 14),
              _MercadoTabs(
                value:    _tab,
                onChange: (t) => setState(() => _tab = t),
              ),
              const SizedBox(height: 12),
              _SearchBar(
                controller: _searchCtrl,
                onChange:   (_) => setState(() {}),
                onClear:    () => setState(() => _searchCtrl.clear()),
              ),
              const SizedBox(height: 12),
            ],
          ),
        ),
        // Position filter (horizontal scroll, full bleed)
        _PosFilter(
          value:    _posFilter,
          onChange: (p) => setState(() => _posFilter = p),
        ),
        const SizedBox(height: 10),
        // Sort row or varianzas legend
        Padding(
          padding: const EdgeInsets.symmetric(horizontal: 16),
          child: _tab == _Tab.libre
              ? _SortRow(sort: _sort, onChange: (s) => setState(() => _sort = s))
              : const _VarianzasLegend(),
        ),
        const SizedBox(height: 8),
        // ── Player list ─────────────────────────────────────────────────────
        Expanded(
          child: RefreshIndicator(
            color:     FLC.green,
            onRefresh: c.loadInitial,
            child: filtered.isEmpty
                ? _EmptyState()
                : ListView.builder(
                    padding:     const EdgeInsets.fromLTRB(16, 0, 16, 24),
                    itemCount:   filtered.length,
                    itemBuilder: (ctx, i) {
                      final p      = filtered[i];
                      final isTop  = i == 0 &&
                          _tab == _Tab.libre &&
                          _sort == _Sort.pts;
                      return Padding(
                        padding: const EdgeInsets.only(bottom: 8),
                        child: _PlayerRow(
                          player:    p,
                          mode:      _tab,
                          rank:      _tab == _Tab.varianzas ? i + 1 : null,
                          highlight: isTop,
                          change:    _fakeChange(p),
                          onTap:     () => Navigator.of(ctx).pushNamed(
                            AppRoutes.playerDetail,
                            arguments: PlayerDetailArgs(player: p),
                          ),
                        ),
                      );
                    },
                  ),
          ),
        ),
      ],
    );
  }

  Widget _buildHeader(int count) {
    return Row(
      crossAxisAlignment: CrossAxisAlignment.end,
      children: [
        Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              'MERCADO',
              style: TextStyle(
                color:      FLC.textMuted,
                fontSize:   12,
                fontWeight: FontWeight.w600,
                letterSpacing: 1.5,
              ),
            ),
            const SizedBox(height: 2),
            Text(
              '$count jugadores',
              style: const TextStyle(
                color:      Colors.white,
                fontSize:   22,
                fontWeight: FontWeight.w800,
                letterSpacing: -0.6,
              ),
            ),
          ],
        ),
        const Spacer(),
        // Budget pill (static mock)
        Container(
          padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 8),
          decoration: BoxDecoration(
            gradient: LinearGradient(
              begin: const Alignment(-0.5, -1),
              end:   const Alignment(0.5, 1),
              colors: [
                FLC.green.withValues(alpha: 0.16),
                FLC.green.withValues(alpha: 0.05),
              ],
            ),
            borderRadius: BorderRadius.circular(12),
            border: Border.all(color: FLC.green.withValues(alpha: 0.28)),
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.end,
            mainAxisSize: MainAxisSize.min,
            children: [
              Text(
                'SALDO',
                style: TextStyle(
                  color:      FLC.green.withValues(alpha: 0.9),
                  fontSize:   9.5,
                  fontWeight: FontWeight.w800,
                  letterSpacing: 1.0,
                ),
              ),
              const SizedBox(height: 2),
              Text.rich(
                TextSpan(children: [
                  const TextSpan(
                    text: '\$45.30',
                    style: TextStyle(
                      color:      Colors.white,
                      fontSize:   17,
                      fontWeight: FontWeight.w800,
                      letterSpacing: -0.5,
                      height: 1,
                    ),
                  ),
                  TextSpan(
                    text: 'M',
                    style: TextStyle(
                      color:      FLC.green,
                      fontSize:   12,
                      fontWeight: FontWeight.w700,
                    ),
                  ),
                ]),
              ),
            ],
          ),
        ),
      ],
    );
  }
}

// ─────────────────────────────────────────────────────────────
// Tab switcher
// ─────────────────────────────────────────────────────────────

class _MercadoTabs extends StatelessWidget {
  final _Tab value;
  final ValueChanged<_Tab> onChange;

  const _MercadoTabs({required this.value, required this.onChange});

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(4),
      decoration: BoxDecoration(
        color:        const Color(0x0AFFFFFF),
        borderRadius: BorderRadius.circular(12),
        border:       Border.all(color: const Color(0x0FFFFFFF)),
      ),
      child: Row(
        children: [
          _tab('Mercado libre',    _Tab.libre),
          _tab('Mayores varianzas', _Tab.varianzas),
        ],
      ),
    );
  }

  Widget _tab(String label, _Tab tab) {
    final active = tab == value;
    return Expanded(
      child: GestureDetector(
        onTap: () => onChange(tab),
        child: AnimatedContainer(
          duration: const Duration(milliseconds: 160),
          padding: const EdgeInsets.symmetric(vertical: 9),
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(9),
            gradient: active
                ? LinearGradient(
                    begin: Alignment.topCenter,
                    end:   Alignment.bottomCenter,
                    colors: [
                      FLC.green.withValues(alpha: 0.18),
                      FLC.green.withValues(alpha: 0.06),
                    ],
                  )
                : null,
            border: active
                ? Border.all(color: FLC.green.withValues(alpha: 0.30))
                : null,
          ),
          child: Text(
            label,
            textAlign: TextAlign.center,
            style: TextStyle(
              color:      active ? Colors.white : FLC.textSecondary,
              fontWeight: active ? FontWeight.w700 : FontWeight.w600,
              fontSize:   13,
            ),
          ),
        ),
      ),
    );
  }
}

// ─────────────────────────────────────────────────────────────
// Search bar
// ─────────────────────────────────────────────────────────────

class _SearchBar extends StatelessWidget {
  final TextEditingController controller;
  final ValueChanged<String>  onChange;
  final VoidCallback          onClear;

  const _SearchBar({
    required this.controller,
    required this.onChange,
    required this.onClear,
  });

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
      decoration: BoxDecoration(
        color:        const Color(0x0AFFFFFF),
        borderRadius: BorderRadius.circular(14),
        border:       Border.all(color: const Color(0x12FFFFFF)),
      ),
      child: Row(
        children: [
          Icon(Icons.search_rounded, color: FLC.textMuted, size: 18),
          const SizedBox(width: 10),
          Expanded(
            child: TextField(
              controller: controller,
              onChanged:  onChange,
              style: const TextStyle(color: Colors.white, fontSize: 14),
              decoration: const InputDecoration(
                hintText:      'Buscar jugador o equipo…',
                isDense:       true,
                border:        InputBorder.none,
                contentPadding: EdgeInsets.zero,
                filled:        false,
              ),
            ),
          ),
          if (controller.text.isNotEmpty)
            GestureDetector(
              onTap: onClear,
              child: Icon(Icons.close_rounded,
                  color: FLC.textSecondary, size: 16),
            ),
        ],
      ),
    );
  }
}

// ─────────────────────────────────────────────────────────────
// Position filter chips
// ─────────────────────────────────────────────────────────────

class _PosFilter extends StatelessWidget {
  final String value;
  final ValueChanged<String> onChange;

  const _PosFilter({required this.value, required this.onChange});

  static const _opts = ['TODOS', 'ARQ', 'DEF', 'VOL', 'DEL'];

  @override
  Widget build(BuildContext context) {
    return SingleChildScrollView(
      scrollDirection: Axis.horizontal,
      padding:         const EdgeInsets.symmetric(horizontal: 16),
      child: Row(
        children: _opts.map((o) {
          final active = o == value;
          final color  = _posOptColor(o);
          return Padding(
            padding: const EdgeInsets.only(right: 6),
            child: GestureDetector(
              onTap: () => onChange(o),
              child: AnimatedContainer(
                duration: const Duration(milliseconds: 150),
                padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 8),
                decoration: BoxDecoration(
                  color: active
                      ? (o == 'TODOS'
                          ? const Color(0x1AFFFFFF)
                          : color.withValues(alpha: 0.15))
                      : const Color(0x08FFFFFF),
                  borderRadius: BorderRadius.circular(999),
                  border: Border.all(
                    color: active
                        ? (o == 'TODOS'
                            ? const Color(0x2EFFFFFF)
                            : color.withValues(alpha: 0.50))
                        : const Color(0x0FFFFFFF),
                  ),
                ),
                child: Text(
                  o == 'TODOS' ? 'Todos' : o,
                  style: TextStyle(
                    color: active
                        ? (o == 'TODOS' ? Colors.white : color)
                        : FLC.textSecondary,
                    fontWeight: FontWeight.w700,
                    fontSize:   12.5,
                    letterSpacing: 0.2,
                  ),
                ),
              ),
            ),
          );
        }).toList(),
      ),
    );
  }
}

// ─────────────────────────────────────────────────────────────
// Sort row
// ─────────────────────────────────────────────────────────────

class _SortRow extends StatelessWidget {
  final _Sort              sort;
  final ValueChanged<_Sort> onChange;

  const _SortRow({required this.sort, required this.onChange});

  static const _opts = [
    (_Sort.pts,   'Puntos'),
    (_Sort.price, 'Precio'),
    (_Sort.trend, 'Tendencia'),
  ];

  @override
  Widget build(BuildContext context) {
    return Row(
      children: [
        Text(
          'ORDENAR POR',
          style: TextStyle(
            color:      FLC.textMuted,
            fontSize:   11,
            fontWeight: FontWeight.w700,
            letterSpacing: 0.8,
          ),
        ),
        const Spacer(),
        Row(
          children: _opts.map((rec) {
            final (s, label) = rec;
            final active = s == sort;
            return GestureDetector(
              onTap: () => onChange(s),
              child: AnimatedContainer(
                duration: const Duration(milliseconds: 150),
                padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                margin:  const EdgeInsets.only(left: 4),
                decoration: BoxDecoration(
                  color:        active ? const Color(0x14FFFFFF) : Colors.transparent,
                  borderRadius: BorderRadius.circular(8),
                ),
                child: Text(
                  label,
                  style: TextStyle(
                    color:      active ? Colors.white : FLC.textSecondary,
                    fontWeight: FontWeight.w600,
                    fontSize:   12,
                  ),
                ),
              ),
            );
          }).toList(),
        ),
      ],
    );
  }
}

// ─────────────────────────────────────────────────────────────
// Varianzas legend
// ─────────────────────────────────────────────────────────────

class _VarianzasLegend extends StatelessWidget {
  const _VarianzasLegend();

  @override
  Widget build(BuildContext context) {
    return Row(
      children: [
        Text(
          'ÚLTIMOS 7 DÍAS',
          style: TextStyle(
            color:      FLC.textMuted,
            fontSize:   11,
            fontWeight: FontWeight.w700,
            letterSpacing: 0.8,
          ),
        ),
        const SizedBox(width: 10),
        const Expanded(child: Divider(color: Color(0x0DFFFFFF), height: 1)),
        const SizedBox(width: 10),
        _dot(FLC.green, 'Subió'),
        const SizedBox(width: 12),
        _dot(FLC.red,   'Bajó'),
      ],
    );
  }

  Widget _dot(Color c, String label) => Row(
    mainAxisSize: MainAxisSize.min,
    children: [
      Container(
        width: 7, height: 7,
        decoration: BoxDecoration(shape: BoxShape.circle, color: c),
      ),
      const SizedBox(width: 4),
      Text(label,
          style: TextStyle(color: FLC.textSecondary, fontSize: 11)),
    ],
  );
}

// ─────────────────────────────────────────────────────────────
// Empty state
// ─────────────────────────────────────────────────────────────

class _EmptyState extends StatelessWidget {
  @override
  Widget build(BuildContext context) {
    return ListView(
      padding: const EdgeInsets.fromLTRB(16, 8, 16, 24),
      children: [
        Container(
          padding: const EdgeInsets.symmetric(vertical: 32),
          decoration: BoxDecoration(
            color:        const Color(0x0AFFFFFF),
            borderRadius: BorderRadius.circular(18),
            border:       Border.all(color: const Color(0x0DFFFFFF)),
          ),
          child: Column(
            children: [
              Icon(Icons.search_off_rounded, color: FLC.textMuted, size: 40),
              const SizedBox(height: 12),
              const Text(
                'Sin resultados',
                style: TextStyle(
                    color: Colors.white, fontWeight: FontWeight.w700, fontSize: 15),
              ),
              const SizedBox(height: 4),
              Text(
                'Probá con otro nombre o equipo.',
                style: TextStyle(color: FLC.textSecondary, fontSize: 12),
              ),
            ],
          ),
        ),
      ],
    );
  }
}

// ─────────────────────────────────────────────────────────────
// Player row
// ─────────────────────────────────────────────────────────────

class _PlayerRow extends StatelessWidget {
  final Player       player;
  final _Tab         mode;
  final int?         rank;
  final bool         highlight;
  final double       change;
  final VoidCallback onTap;

  const _PlayerRow({
    required this.player,
    required this.mode,
    required this.rank,
    required this.highlight,
    required this.change,
    required this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    final isVar = mode == _Tab.varianzas;
    final posC  = _posPlayerColor(player.position);

    final up   = change > 0;
    final flat = change == 0.0;
    final varColor  = flat ? FLC.textSecondary : (up ? FLC.green : FLC.red);
    final varBg     = flat
        ? const Color(0x0AFFFFFF)
        : (up ? const Color(0x1A1FD672) : const Color(0x1AFF5468));
    final varBorder = flat
        ? const Color(0x0FFFFFFF)
        : (up ? const Color(0x401FD672) : const Color(0x40FF5468));

    return GestureDetector(
      onTap: onTap,
      child: Container(
        padding: const EdgeInsets.all(16),
        decoration: BoxDecoration(
          gradient: highlight
              ? const LinearGradient(
                  begin: Alignment.topLeft,
                  end:   Alignment.bottomRight,
                  colors: [Color(0x1A1FD672), Color(0x06FFFFFF)],
                )
              : null,
          color:        highlight ? null : const Color(0x09FFFFFF),
          borderRadius: BorderRadius.circular(18),
          border: Border.all(
            color: highlight
                ? const Color(0x401FD672)
                : const Color(0x0DFFFFFF),
          ),
        ),
        child: Row(
          children: [
            // Rank pill (varianzas only)
            if (isVar && rank != null) ...[
              Container(
                width:  26,
                height: 26,
                decoration: BoxDecoration(
                  color: rank! <= 3
                      ? const Color(0x261FD672)
                      : const Color(0x0DFFFFFF),
                  borderRadius: BorderRadius.circular(8),
                ),
                alignment: Alignment.center,
                child: Text(
                  '$rank',
                  style: TextStyle(
                    color:      rank! <= 3 ? FLC.green : FLC.textSecondary,
                    fontSize:   12.5,
                    fontWeight: FontWeight.w800,
                  ),
                ),
              ),
              const SizedBox(width: 10),
            ],
            // Avatar + mini crest
            _Avatar(player: player, posColor: posC),
            const SizedBox(width: 14),
            // Name + team + position
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      Flexible(
                        child: Text(
                          player.name,
                          overflow: TextOverflow.ellipsis,
                          style: const TextStyle(
                            color:      Colors.white,
                            fontWeight: FontWeight.w700,
                            fontSize:   16,
                            letterSpacing: -0.2,
                          ),
                        ),
                      ),
                      if (highlight) ...[
                        const SizedBox(width: 6),
                        const Icon(Icons.local_fire_department_rounded,
                            color: Color(0xFFFFB025), size: 14),
                      ],
                    ],
                  ),
                  const SizedBox(height: 4),
                  Text(
                    player.team.name,
                    overflow: TextOverflow.ellipsis,
                    style: TextStyle(
                      color:      FLC.textSecondary,
                      fontSize:   12,
                      fontWeight: FontWeight.w500,
                    ),
                  ),
                  const SizedBox(height: 8),
                  Row(
                    children: [
                      PosBadge.fromPosition(player.position),
                      const SizedBox(width: 8),
                      Text(
                        '${player.points} pts',
                        style: TextStyle(
                          color:      FLC.textMuted,
                          fontSize:   12,
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                    ],
                  ),
                ],
              ),
            ),
            const SizedBox(width: 12),
            // Right cluster
            if (isVar)
              _VarCluster(
                change:    change,
                price:     player.price,
                varColor:  varColor,
                varBg:     varBg,
                varBorder: varBorder,
                flat:      flat,
                up:        up,
              )
            else
              _PriceCluster(price: player.price, points: player.points),
          ],
        ),
      ),
    );
  }
}

// ── Avatar ───────────────────────────────────────────────────

class _Avatar extends StatelessWidget {
  final Player player;
  final Color  posColor;

  const _Avatar({required this.player, required this.posColor});

  static String _abbr(String name) {
    final parts = name.trim().split(RegExp(r'\s+'));
    if (parts.isEmpty) return '??';
    final last = parts.last;
    return last.substring(0, last.length.clamp(0, 2)).toUpperCase();
  }

  @override
  Widget build(BuildContext context) {
    return SizedBox(
      width:  58,
      height: 58,
      child: Stack(
        clipBehavior: Clip.none,
        children: [
          Container(
            width:  54,
            height: 54,
            decoration: BoxDecoration(
              borderRadius: BorderRadius.circular(14),
              gradient: LinearGradient(
                begin: const Alignment(-0.5, -1),
                end:   const Alignment(0.5, 1),
                colors: [
                  posColor.withValues(alpha: 0.45),
                  posColor.withValues(alpha: 0.10),
                ],
              ),
              border: Border.all(color: posColor.withValues(alpha: 0.40)),
            ),
            alignment: Alignment.center,
            child: Text(
              _abbr(player.name),
              style: TextStyle(
                color:      posColor,
                fontWeight: FontWeight.w800,
                fontSize:   17,
                letterSpacing: 0.2,
              ),
            ),
          ),
          Positioned(
            bottom: -4,
            right:  -4,
            child: TeamCrest(team: player.team, size: 22),
          ),
        ],
      ),
    );
  }
}

// ── Price cluster (libre tab) ────────────────────────────────

class _PriceCluster extends StatelessWidget {
  final double price;
  final int points;

  const _PriceCluster({required this.price, required this.points});

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.end,
      children: [
        Container(
          padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
          decoration: BoxDecoration(
            color:        const Color(0x1F1FD672),
            borderRadius: BorderRadius.circular(12),
            border:       Border.all(color: const Color(0x471FD672)),
          ),
          child: Text(
            '\$${price.toStringAsFixed(2)}M',
            style: const TextStyle(
              color:      FLC.green,
              fontWeight: FontWeight.w800,
              fontSize:   15.5,
              letterSpacing: -0.3,
            ),
          ),
        ),
        const SizedBox(height: 8),
        Text.rich(
          TextSpan(children: [
            TextSpan(
              text: '$points',
              style: const TextStyle(
                color:      Colors.white,
                fontSize:   17,
                fontWeight: FontWeight.w800,
                letterSpacing: -0.5,
                height: 1,
              ),
            ),
            TextSpan(
              text: ' pts',
              style: TextStyle(
                color:      FLC.textMuted,
                fontSize:   11,
                fontWeight: FontWeight.w700,
                letterSpacing: 0.4,
              ),
            ),
          ]),
        ),
      ],
    );
  }
}

// ── Varianzas cluster ─────────────────────────────────────────

class _VarCluster extends StatelessWidget {
  final double change;
  final double price;
  final Color  varColor;
  final Color  varBg;
  final Color  varBorder;
  final bool   flat;
  final bool   up;

  const _VarCluster({
    required this.change,
    required this.price,
    required this.varColor,
    required this.varBg,
    required this.varBorder,
    required this.flat,
    required this.up,
  });

  @override
  Widget build(BuildContext context) {
    final arrow = flat ? '–' : (up ? '▲' : '▼');
    final sign  = flat ? '' : (up ? '+' : '−');
    final str   = '\$${change.abs().toStringAsFixed(2)}M';

    return Column(
      crossAxisAlignment: CrossAxisAlignment.end,
      children: [
        Container(
          padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
          decoration: BoxDecoration(
            color:        varBg,
            borderRadius: BorderRadius.circular(12),
            border:       Border.all(color: varBorder),
          ),
          child: Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              Text(
                arrow,
                style: TextStyle(color: varColor, fontSize: 11, height: 1),
              ),
              const SizedBox(width: 4),
              Text(
                flat ? '–' : '$sign$str',
                style: TextStyle(
                  color:      varColor,
                  fontWeight: FontWeight.w800,
                  fontSize:   15,
                  letterSpacing: -0.2,
                ),
              ),
            ],
          ),
        ),
        const SizedBox(height: 8),
        Text.rich(
          TextSpan(children: [
            TextSpan(
              text: 'actual ',
              style: TextStyle(
                color:      FLC.textMuted,
                fontSize:   12,
                fontWeight: FontWeight.w600,
              ),
            ),
            TextSpan(
              text: '\$$price M',
              style: const TextStyle(
                color:      Colors.white,
                fontSize:   12.5,
                fontWeight: FontWeight.w700,
              ),
            ),
          ]),
        ),
      ],
    );
  }
}
