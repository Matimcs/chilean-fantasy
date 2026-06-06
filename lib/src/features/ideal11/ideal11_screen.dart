import 'dart:ui';
import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../design/tokens.dart';
import '../../domain/models.dart';
import '../../state/fantasy_controller.dart';
import '../../widgets/glass_card.dart';
import '../../widgets/pos_badge.dart';
import '../../widgets/team_crest.dart';

// ── top-level helpers ─────────────────────────────────────────────────────────

Color _posColorFor(PlayerPosition pos) {
  switch (pos) {
    case PlayerPosition.arquero:   return FLC.posARQ;
    case PlayerPosition.defensa:   return FLC.posDEF;
    case PlayerPosition.volante:   return FLC.posVOL;
    case PlayerPosition.delantero: return FLC.posDEL;
  }
}

String _twoLetters(String name) {
  final parts = name.trim().split(RegExp(r'\s+'));
  if (parts.isEmpty) return '?';
  if (parts.length == 1) {
    return parts[0].substring(0, parts[0].length.clamp(0, 2)).toUpperCase();
  }
  return '${parts[0][0]}${parts.last[0]}'.toUpperCase();
}

String _lastName(String name) {
  final parts = name.trim().split(RegExp(r'\s+'));
  return parts.length >= 2 ? parts.last : parts.first;
}

// ─────────────────────────────────────────────────────────────────────────────
// Screen
// ─────────────────────────────────────────────────────────────────────────────

class Ideal11Screen extends StatefulWidget {
  const Ideal11Screen({super.key});

  @override
  State<Ideal11Screen> createState() => _Ideal11ScreenState();
}

class _Ideal11ScreenState extends State<Ideal11Screen> {
  String  _formation = '4-3-3';
  Player? _selected;

  /// Parse 'D-M-F' into (D, M, F) counts.
  (int, int, int) _parseFm(String f) {
    final p = f.split('-').map(int.parse).toList();
    return (p[0], p[1], p[2]);
  }

  @override
  Widget build(BuildContext context) {
    final c = context.watch<FantasyController>();

    if (c.isLoading && c.players.isEmpty) {
      return const Center(child: CircularProgressIndicator(color: FLC.green));
    }

    final (nDef, nMid, nFwd) = _parseFm(_formation);

    List<Player> best(PlayerPosition pos, int n) =>
        (c.players.where((p) => p.position == pos).toList()
              ..sort((a, b) {
                // 11 ideal por PRECIO (los más valiosos por posición). Empate → puntos.
                final pd = b.price.compareTo(a.price);
                return pd != 0 ? pd : b.points.compareTo(a.points);
              }))
            .take(n)
            .toList();

    final gks  = best(PlayerPosition.arquero,   1);
    final defs = best(PlayerPosition.defensa,    nDef);
    final mids = best(PlayerPosition.volante,    nMid);
    final fwds = best(PlayerPosition.delantero,  nFwd);
    final all  = [...gks, ...defs, ...mids, ...fwds];
    final empty = all.isEmpty;

    final captain = empty
        ? null
        : all.reduce((a, b) => a.price >= b.price ? a : b);

    final totalPrice = all.fold<double>(0.0, (s, p) => s + p.price);

    return RefreshIndicator(
      color: FLC.green,
      onRefresh: c.loadInitial,
      child: ListView(
        padding: const EdgeInsets.fromLTRB(16, 4, 16, 28),
        children: [
          _Header(totalPrice: totalPrice, empty: empty),
          const SizedBox(height: 14),
          _FormationTabs(
            current: _formation,
            onChange: (f) => setState(() {
              _formation = f;
              _selected  = null;
            }),
          ),
          const SizedBox(height: 14),
          _PitchView(
            gks: gks, defs: defs, mids: mids, fwds: fwds,
            selected: _selected,
            captain:  captain,
            empty:    empty,
            onSelect: (p) =>
                setState(() => _selected = (_selected == p) ? null : p),
          ),
          const SizedBox(height: 14),
          if (_selected != null)
            _PlayerDetailCard(
              player:    _selected!,
              isCaptain: _selected == captain,
              onClose:   () => setState(() => _selected = null),
            )
          else
            _SummaryCard(
              formation:  _formation,
              totalPrice: totalPrice,
              count:      all.length,
            ),
          if (!empty) ...[
            const SizedBox(height: 16),
            _StatsRow(players: all),
          ],
        ],
      ),
    );
  }
}

// ─────────────────────────────────────────────────────────────
// Header
// ─────────────────────────────────────────────────────────────

class _Header extends StatelessWidget {
  final double totalPrice;
  final bool empty;
  const _Header({required this.totalPrice, required this.empty});

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          '11 IDEAL · FECHA 14',
          style: TextStyle(
            color: FLC.textMuted,
            fontSize: 12,
            fontWeight: FontWeight.w600,
            letterSpacing: 1.5,
          ),
        ),
        const SizedBox(height: 4),
        Row(
          crossAxisAlignment: CrossAxisAlignment.baseline,
          textBaseline: TextBaseline.alphabetic,
          children: [
            Text(
              '\$${totalPrice.toStringAsFixed(2)}M',
              style: const TextStyle(
                color: Colors.white,
                fontSize: 26,
                fontWeight: FontWeight.w800,
                letterSpacing: -0.8,
              ),
            ),
            const SizedBox(width: 6),
            Text(
              'total',
              style: TextStyle(
                color: FLC.textSecondary,
                fontSize: 13,
                fontWeight: FontWeight.w600,
              ),
            ),
            const Spacer(),
            if (!empty)
              Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Icon(Icons.local_fire_department_rounded,
                      color: FLC.green, size: 14),
                  const SizedBox(width: 4),
                  Text(
                    'Top fecha',
                    style: TextStyle(
                        color: FLC.green,
                        fontSize: 12,
                        fontWeight: FontWeight.w700),
                  ),
                ],
              ),
          ],
        ),
      ],
    );
  }
}

// ─────────────────────────────────────────────────────────────
// Formation tabs
// ─────────────────────────────────────────────────────────────

class _FormationTabs extends StatelessWidget {
  final String current;
  final ValueChanged<String> onChange;

  const _FormationTabs({required this.current, required this.onChange});

  static const _opts = [
    '5-4-1', '5-3-2', '5-2-3', '4-5-1', '4-4-2', '4-3-3',
    '4-2-4', '3-6-1', '3-5-2', '3-4-3', '3-3-4',
  ];

  @override
  Widget build(BuildContext context) {
    return SizedBox(
      height: 38,
      child: ListView.separated(
        scrollDirection: Axis.horizontal,
        itemCount: _opts.length,
        separatorBuilder: (_, __) => const SizedBox(width: 8),
        itemBuilder: (_, i) {
          final o = _opts[i];
          final active = o == current;
          return GestureDetector(
            onTap: () => onChange(o),
            child: AnimatedContainer(
              duration: const Duration(milliseconds: 180),
              alignment: Alignment.center,
              padding: const EdgeInsets.symmetric(horizontal: 16),
              decoration: BoxDecoration(
                borderRadius: BorderRadius.circular(20),
                color: active ? null : const Color(0x0AFFFFFF),
                gradient: active
                    ? LinearGradient(
                        begin: Alignment.topCenter,
                        end: Alignment.bottomCenter,
                        colors: [
                          FLC.green.withValues(alpha: 0.20),
                          FLC.green.withValues(alpha: 0.07),
                        ],
                      )
                    : null,
                border: Border.all(
                    color: active
                        ? FLC.green.withValues(alpha: 0.40)
                        : const Color(0x0FFFFFFF)),
              ),
              child: Text(
                o,
                style: TextStyle(
                  color: active ? Colors.white : FLC.textSecondary,
                  fontWeight: FontWeight.w700,
                  fontSize: 12.5,
                  letterSpacing: 0.5,
                ),
              ),
            ),
          );
        },
      ),
    );
  }
}

// ─────────────────────────────────────────────────────────────
// Pitch
// ─────────────────────────────────────────────────────────────

class _PitchView extends StatelessWidget {
  final List<Player> gks, defs, mids, fwds;
  final Player?      selected;
  final Player?      captain;
  final bool         empty;
  final ValueChanged<Player> onSelect;

  const _PitchView({
    required this.gks,
    required this.defs,
    required this.mids,
    required this.fwds,
    required this.selected,
    required this.captain,
    required this.empty,
    required this.onSelect,
  });

  @override
  Widget build(BuildContext context) {
    return AspectRatio(
      aspectRatio: 7 / 9,
      child: ClipRRect(
        borderRadius: BorderRadius.circular(18),
        child: Container(
          decoration: const BoxDecoration(
            gradient: LinearGradient(
              begin: Alignment.topCenter,
              end: Alignment.bottomCenter,
              colors: [Color(0xFF0A3018), Color(0xFF08220F), Color(0xFF061A0B)],
              stops:  [0.0, 0.5, 1.0],
            ),
          ),
          child: Stack(
            children: [
              Positioned.fill(child: CustomPaint(painter: _PitchPainter())),
              Positioned.fill(child: _MowedStripes()),
              Positioned.fill(
                child: DecoratedBox(
                  decoration: BoxDecoration(
                    gradient: RadialGradient(
                      center: const Alignment(0, 1.1),
                      radius: 1.2,
                      colors: [
                        FLC.green.withValues(alpha: 0.18),
                        Colors.transparent,
                      ],
                      stops: const [0.0, 0.6],
                    ),
                  ),
                ),
              ),
              if (empty)
                Center(
                  child: Column(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      const Icon(Icons.sports_soccer,
                          color: Colors.white38, size: 48),
                      const SizedBox(height: 12),
                      Text(
                        'Sin datos de jugadores',
                        style: TextStyle(
                          color: Colors.white.withValues(alpha: 0.6),
                          fontSize: 15,
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                      const SizedBox(height: 6),
                      Text(
                        'Desliza hacia abajo para recargar',
                        style: TextStyle(
                          color: Colors.white.withValues(alpha: 0.4),
                          fontSize: 12,
                        ),
                      ),
                    ],
                  ),
                )
              else
                LayoutBuilder(builder: (_, box) {
                  final w = box.maxWidth;
                  final h = box.maxHeight;
                  // Row y-positions: GK=78%, DEF=60%, MID=40%, FWD=17%
                  // (shifted up so GK label doesn't clip at the bottom of the pitch)
                  const rowYFixed = [0.78, 0.60, 0.40, 0.17];
                  final rows = [gks, defs, mids, fwds];

                  return Stack(
                    children: [
                      for (var r = 0; r < rows.length; r++)
                        for (var i = 0; i < rows[r].length; i++)
                          _positionedToken(
                            w:       w,
                            h:       h,
                            colFrac: (i + 1) / (rows[r].length + 1),
                            topFrac: rowYFixed[r],
                            player:  rows[r][i],
                          ),
                    ],
                  );
                }),
            ],
          ),
        ),
      ),
    );
  }

  Widget _positionedToken({
    required double w,
    required double h,
    required double colFrac,
    required double topFrac,
    required Player player,
  }) {
    final isSel = selected == player;
    final isCap = captain  == player;
    // Offset so the circle center (at x=36, y=21 of the 72-wide token) aligns
    // with (colFrac*w, topFrac*h).
    return Positioned(
      left: colFrac * w - 36,
      top:  topFrac * h - 21,
      child: GestureDetector(
        onTap: () => onSelect(player),
        child: AnimatedScale(
          scale:    isSel ? 1.08 : 1.0,
          duration: const Duration(milliseconds: 180),
          child: _PlayerToken(
            player:     player,
            isCaptain:  isCap,
            isSelected: isSel,
          ),
        ),
      ),
    );
  }
}

// ─────────────────────────────────────────────────────────────
// Mowed stripes overlay
// ─────────────────────────────────────────────────────────────

class _MowedStripes extends StatelessWidget {
  @override
  Widget build(BuildContext context) {
    return LayoutBuilder(builder: (_, box) {
      const bands = 5;
      final bandH = box.maxHeight / bands;
      return Stack(
        children: List.generate(bands, (i) => Positioned(
          top:    i * bandH,
          left:   0,
          right:  0,
          height: bandH,
          child: DecoratedBox(
            decoration: BoxDecoration(
              color: i.isEven
                  ? Colors.white.withValues(alpha: 0.025)
                  : Colors.transparent,
            ),
          ),
        )),
      );
    });
  }
}

// ─────────────────────────────────────────────────────────────
// Player token (on pitch)
// ─────────────────────────────────────────────────────────────

class _PlayerToken extends StatelessWidget {
  final Player player;
  final bool   isCaptain;
  final bool   isSelected;

  const _PlayerToken({
    required this.player,
    required this.isCaptain,
    required this.isSelected,
  });

  @override
  Widget build(BuildContext context) {
    final c  = _posColorFor(player.position);
    final ab = _twoLetters(player.name);
    final sn = _lastName(player.name);

    // Colores del equipo para el fondo del círculo
    final tc = TeamCrest.teamColors(player.team.name);

    return SizedBox(
      width: 72,
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          // Círculo principal + badge capitán (sin etiqueta externa del equipo)
          Stack(
            alignment: Alignment.topCenter,
            clipBehavior: Clip.none,
            children: [
              // Círculo: fondo con colores del equipo + borde de posición
              Container(
                width: 42,
                height: 42,
                decoration: BoxDecoration(
                  shape: BoxShape.circle,
                  gradient: LinearGradient(
                    begin: Alignment.topLeft,
                    end: Alignment.bottomRight,
                    colors: [tc.$1, tc.$2],
                  ),
                  border: Border.all(
                    color: c,
                    width: 2.5,
                  ),
                  boxShadow: [
                    BoxShadow(
                      color:      c.withValues(alpha: 0.50),
                      blurRadius: 8,
                      offset:     const Offset(0, 3),
                    ),
                    if (isSelected)
                      const BoxShadow(
                        color:        Colors.white,
                        blurRadius:   0,
                        spreadRadius: 2,
                      ),
                  ],
                ),
                alignment: Alignment.center,
                child: Text(
                  ab,
                  style: const TextStyle(
                    color:      Colors.white,
                    fontWeight: FontWeight.w900,
                    fontSize:   13,
                    letterSpacing: -0.3,
                    height:     1,
                    shadows: [
                      Shadow(color: Colors.black54, blurRadius: 4),
                    ],
                  ),
                ),
              ),
              // Badge capitán (top-right, fuera del círculo)
              if (isCaptain)
                Positioned(
                  top:   -4,
                  right: 6,
                  child: Container(
                    width:  18,
                    height: 18,
                    decoration: const BoxDecoration(
                      shape: BoxShape.circle,
                      color: Color(0xFFFFD400),
                      boxShadow: [
                        BoxShadow(
                          color:        Color(0xFF08220F),
                          blurRadius:   0,
                          spreadRadius: 2,
                        ),
                      ],
                    ),
                    alignment: Alignment.center,
                    child: const Text(
                      'C',
                      style: TextStyle(
                        color:      Color(0xFF1B1300),
                        fontSize:   10,
                        fontWeight: FontWeight.w900,
                        height:     1,
                      ),
                    ),
                  ),
                ),
            ],
          ),
          const SizedBox(height: 6),
          // Name + price label
          ClipRRect(
            borderRadius: BorderRadius.circular(6),
            child: BackdropFilter(
              filter: ImageFilter.blur(sigmaX: 4, sigmaY: 4),
              child: Container(
                constraints: const BoxConstraints(minWidth: 56),
                padding: const EdgeInsets.symmetric(horizontal: 5, vertical: 3),
                decoration: BoxDecoration(
                  color:        const Color(0xCC000000),
                  borderRadius: BorderRadius.circular(6),
                  border:       Border.all(color: const Color(0x14FFFFFF)),
                ),
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Text(
                      sn,
                      textAlign: TextAlign.center,
                      maxLines:  1,
                      overflow:  TextOverflow.ellipsis,
                      style: const TextStyle(
                        color:      Colors.white,
                        fontSize:   11,
                        fontWeight: FontWeight.w700,
                        height:     1.1,
                        letterSpacing: -0.2,
                      ),
                    ),
                    const SizedBox(height: 1),
                    Text(
                      '\$${player.price.toStringAsFixed(2)}M',
                      textAlign: TextAlign.center,
                      style: TextStyle(
                        color:      c,
                        fontSize:   9.5,
                        fontWeight: FontWeight.w800,
                        height:     1.1,
                      ),
                    ),
                  ],
                ),
              ),
            ),
          ),
        ],
      ),
    );
  }
}

// ─────────────────────────────────────────────────────────────
// Player detail card
// ─────────────────────────────────────────────────────────────

class _PlayerDetailCard extends StatelessWidget {
  final Player   player;
  final bool     isCaptain;
  final VoidCallback onClose;

  const _PlayerDetailCard({
    required this.player,
    required this.isCaptain,
    required this.onClose,
  });

  @override
  Widget build(BuildContext context) {
    final c = _posColorFor(player.position);

    return GlassCard(
      padding: EdgeInsets.zero,
      child: Column(
        children: [
          // Header row
          Container(
            padding: const EdgeInsets.fromLTRB(16, 14, 12, 14),
            decoration: BoxDecoration(
              gradient: RadialGradient(
                center: Alignment.topLeft,
                radius: 2.5,
                colors: [c.withValues(alpha: 0.15), Colors.transparent],
              ),
              borderRadius: const BorderRadius.vertical(
                top: Radius.circular(FLC.r22),
              ),
            ),
            child: Row(
              children: [
                // Avatar circle
                Container(
                  width:  52,
                  height: 52,
                  decoration: BoxDecoration(
                    shape: BoxShape.circle,
                    gradient: RadialGradient(
                      center: const Alignment(-0.4, -0.5),
                      radius: 1.0,
                      colors: [c, c.withValues(alpha: 0.50)],
                    ),
                    boxShadow: [
                      BoxShadow(
                        color:     c.withValues(alpha: 0.35),
                        blurRadius: 16,
                      ),
                    ],
                  ),
                  alignment: Alignment.center,
                  child: Text(
                    _twoLetters(player.name),
                    style: const TextStyle(
                      color:      Colors.white,
                      fontWeight: FontWeight.w800,
                      fontSize:   18,
                    ),
                  ),
                ),
                const SizedBox(width: 14),
                // Name + meta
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
                                fontWeight: FontWeight.w800,
                                fontSize:   16,
                              ),
                            ),
                          ),
                          if (isCaptain) ...[
                            const SizedBox(width: 7),
                            Container(
                              padding: const EdgeInsets.symmetric(
                                  horizontal: 5, vertical: 1),
                              decoration: BoxDecoration(
                                borderRadius: BorderRadius.circular(4),
                                border: Border.all(
                                  color: const Color(0xFFFFD400)
                                      .withValues(alpha: 0.4),
                                ),
                              ),
                              child: const Text(
                                'CAPITÁN',
                                style: TextStyle(
                                  color:      Color(0xFFFFD400),
                                  fontSize:   9,
                                  fontWeight: FontWeight.w800,
                                  letterSpacing: 0.6,
                                ),
                              ),
                            ),
                          ],
                        ],
                      ),
                      const SizedBox(height: 5),
                      Row(
                        children: [
                          PosBadge.fromPosition(player.position),
                          const SizedBox(width: 7),
                          TeamCrest(team: player.team, size: 18),
                          const SizedBox(width: 6),
                          Flexible(
                            child: Text(
                              player.team.name,
                              overflow: TextOverflow.ellipsis,
                              style: TextStyle(
                                color:    FLC.textSecondary,
                                fontSize: 12,
                              ),
                            ),
                          ),
                        ],
                      ),
                    ],
                  ),
                ),
                // Close
                IconButton(
                  onPressed: onClose,
                  icon: const Icon(Icons.close_rounded),
                  color:    FLC.textSecondary,
                  iconSize: 18,
                  style: IconButton.styleFrom(
                    backgroundColor: const Color(0x0AFFFFFF),
                    minimumSize:     const Size(32, 32),
                    tapTargetSize:   MaterialTapTargetSize.shrinkWrap,
                    padding:         EdgeInsets.zero,
                  ),
                ),
              ],
            ),
          ),
          const Divider(height: 1, color: Color(0x0DFFFFFF)),
          // Stats 3-col
          IntrinsicHeight(
            child: Row(
              children: [
                _StatCell(label: 'Precio',  value: '\$${player.price.toStringAsFixed(2)}M', accent: c),
                const VerticalDivider(width: 1, color: Color(0x0DFFFFFF)),
                _StatCell(label: 'Puntos',  value: '${player.points}'),
                const VerticalDivider(width: 1, color: Color(0x0DFFFFFF)),
                _StatCell(label: 'Forma',   value: '▲ +8', valueColor: FLC.green),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

// ─────────────────────────────────────────────────────────────
// Shared stat cell
// ─────────────────────────────────────────────────────────────

class _StatCell extends StatelessWidget {
  final String label;
  final String value;
  final Color? accent;
  final Color? valueColor;

  const _StatCell({
    required this.label,
    required this.value,
    this.accent,
    this.valueColor,
  });

  @override
  Widget build(BuildContext context) {
    return Expanded(
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              label.toUpperCase(),
              style: TextStyle(
                color:      FLC.textMuted,
                fontSize:   10,
                fontWeight: FontWeight.w700,
                letterSpacing: 1.0,
              ),
            ),
            const SizedBox(height: 2),
            Text(
              value,
              style: TextStyle(
                color:      valueColor ?? accent ?? Colors.white,
                fontSize:   18,
                fontWeight: FontWeight.w800,
                letterSpacing: -0.5,
              ),
            ),
          ],
        ),
      ),
    );
  }
}

// ─────────────────────────────────────────────────────────────
// Summary card
// ─────────────────────────────────────────────────────────────

class _SummaryCard extends StatelessWidget {
  final String formation;
  final double totalPrice;
  final int    count;

  const _SummaryCard({
    required this.formation,
    required this.totalPrice,
    required this.count,
  });

  @override
  Widget build(BuildContext context) {
    return GlassCard(
      padding: EdgeInsets.zero,
      child: IntrinsicHeight(
        child: Row(
          children: [
            _StatCell(
                label: 'Jugadores',
                value: '$count/11',
                accent: FLC.green),
            const VerticalDivider(width: 1, color: Color(0x0DFFFFFF)),
            _StatCell(label: 'Precio total', value: '\$${totalPrice.toStringAsFixed(2)}M'),
            const VerticalDivider(width: 1, color: Color(0x0DFFFFFF)),
            _StatCell(label: 'Formación',    value: formation),
          ],
        ),
      ),
    );
  }
}

// ─────────────────────────────────────────────────────────────
// Stats row (precio por línea)
// ─────────────────────────────────────────────────────────────

class _StatsRow extends StatelessWidget {
  final List<Player> players;
  const _StatsRow({required this.players});

  @override
  Widget build(BuildContext context) {
    const lines = [
      (PlayerPosition.arquero,   'ARQ', FLC.posARQ),
      (PlayerPosition.defensa,   'DEF', FLC.posDEF),
      (PlayerPosition.volante,   'VOL', FLC.posVOL),
      (PlayerPosition.delantero, 'DEL', FLC.posDEL),
    ];

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const Text(
          'Precio por línea',
          style: TextStyle(
            color:      Colors.white,
            fontWeight: FontWeight.w700,
            fontSize:   14,
          ),
        ),
        const SizedBox(height: 10),
        Row(
          children: List.generate(lines.length, (idx) {
            final (pos, label, color) = lines[idx];
            final group = players.where((p) => p.position == pos).toList();
            final price = group.fold<double>(0.0, (s, p) => s + p.price);
            final cnt   = group.length;

            return Expanded(
              child: Container(
                margin: EdgeInsets.only(right: idx < lines.length - 1 ? 8 : 0),
                padding: const EdgeInsets.symmetric(vertical: 12, horizontal: 6),
                decoration: BoxDecoration(
                  gradient: LinearGradient(
                    begin: const Alignment(-0.5, -1),
                    end:   const Alignment(0.5, 1),
                    colors: [
                      color.withValues(alpha: 0.15),
                      color.withValues(alpha: 0.05),
                    ],
                  ),
                  borderRadius: BorderRadius.circular(14),
                  border: Border.all(color: color.withValues(alpha: 0.28)),
                ),
                child: Column(
                  children: [
                    Text(
                      label,
                      style: TextStyle(
                        color:      color,
                        fontSize:   10,
                        fontWeight: FontWeight.w800,
                        letterSpacing: 0.6,
                      ),
                    ),
                    const SizedBox(height: 4),
                    Text.rich(
                      TextSpan(children: [
                        TextSpan(
                          text: '\$${price.toStringAsFixed(2)}',
                          style: const TextStyle(
                            color:      Colors.white,
                            fontSize:   14,
                            fontWeight: FontWeight.w800,
                            letterSpacing: -0.5,
                          ),
                        ),
                        TextSpan(
                          text: 'M',
                          style: TextStyle(
                              color: FLC.textSecondary, fontSize: 10),
                        ),
                      ]),
                    ),
                    const SizedBox(height: 2),
                    Text(
                      '$cnt jug.',
                      style: TextStyle(color: FLC.textMuted, fontSize: 10),
                    ),
                  ],
                ),
              ),
            );
          }),
        ),
      ],
    );
  }
}

// ─────────────────────────────────────────────────────────────
// Pitch line painter  (maps SVG viewBox 70×90 → canvas)
// ─────────────────────────────────────────────────────────────

class _PitchPainter extends CustomPainter {
  @override
  void paint(Canvas canvas, Size size) {
    // With AspectRatio(7/9): size.width/70 == size.height/90, so shapes are undistorted.
    final sw = size.width  / 70;
    final sh = size.height / 90;

    double px(double v) => v * sw;
    double py(double v) => v * sh;

    final line = Paint()
      ..color       = Colors.white.withValues(alpha: 0.45)
      ..strokeWidth = 0.22 * sw
      ..style       = PaintingStyle.stroke
      ..strokeCap   = StrokeCap.round;

    final dot = Paint()
      ..color = Colors.white.withValues(alpha: 0.55)
      ..style = PaintingStyle.fill;

    // Outer border
    canvas.drawRect(Rect.fromLTWH(px(2), py(2), px(66), py(86)), line);
    // Halfway
    canvas.drawLine(Offset(px(2), py(45)), Offset(px(68), py(45)), line);
    // Centre circle + dot
    canvas.drawCircle(Offset(px(35), py(45)), px(7), line);
    canvas.drawCircle(Offset(px(35), py(45)), px(0.4), dot);

    // Top penalty box + goal box
    canvas.drawRect(Rect.fromLTWH(px(14), py(2),  px(42), py(11)), line);
    canvas.drawRect(Rect.fromLTWH(px(24), py(2),  px(22), py(4)),  line);
    // Top D-arc (sweep=0 → clockwise=false in Flutter)
    canvas.drawPath(
      Path()
        ..moveTo(px(22), py(13))
        ..arcToPoint(Offset(px(48), py(13)),
            radius: Radius.circular(px(9)),
            clockwise: false,
            largeArc: false),
      line,
    );
    canvas.drawCircle(Offset(px(35), py(9)), px(0.4), dot);

    // Bottom penalty box + goal box
    canvas.drawRect(Rect.fromLTWH(px(14), py(77), px(42), py(11)), line);
    canvas.drawRect(Rect.fromLTWH(px(24), py(84), px(22), py(4)),  line);
    // Bottom D-arc (sweep=1 → clockwise=true)
    canvas.drawPath(
      Path()
        ..moveTo(px(22), py(77))
        ..arcToPoint(Offset(px(48), py(77)),
            radius: Radius.circular(px(9)),
            clockwise: true,
            largeArc: false),
      line,
    );
    canvas.drawCircle(Offset(px(35), py(81)), px(0.4), dot);
  }

  @override
  bool shouldRepaint(covariant _PitchPainter old) => false;
}
