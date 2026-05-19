import 'package:flutter/material.dart';
import '../domain/models.dart';

// ── Tipos de patrón geométrico ────────────────────────────────────
enum _Pat {
  diagonal,  // triángulo inferior-izquierdo en color B
  horizBot,  // mitad inferior en color B
  horizTop,  // mitad superior en color B
  vertical,  // mitad derecha en color B
  cross,     // cruz en color B sobre fondo A
  triVert,   // tres franjas verticales: A | C | B
  stripeH,   // franja horizontal central en color B
}

// ── Configuración de cada escudo ──────────────────────────────────
class _Cfg {
  final Color a;          // color principal (fondo base)
  final Color b;          // color secundario (patrón)
  final Color? c;         // color terciario (triVert central)
  final _Pat pat;
  final String abbr;      // abreviación (1-3 chars)
  final Color ink;        // color del texto

  const _Cfg({
    required this.a,
    required this.b,
    this.c,
    required this.pat,
    required this.abbr,
    this.ink = Colors.white,
  });
}

// ── Widget principal ──────────────────────────────────────────────
class TeamCrest extends StatelessWidget {
  final Team team;
  final double size;

  const TeamCrest({super.key, required this.team, this.size = 28});

  @override
  Widget build(BuildContext context) {
    final cfg = _resolve(team.name);
    return CustomPaint(
      size: Size(size, size),
      painter: _CrestPainter(cfg: cfg),
    );
  }

  /// Colores (primario, secundario) para uso externo (accentos de tarjetas, etc.)
  static (Color, Color) teamColors(String name) {
    final c = _resolve(name);
    return (c.a, c.b);
  }

  // ── Resolución de configuración por nombre ─────────────────────
  static _Cfg _resolve(String raw) {
    final n = raw.toUpperCase();

    // Colo Colo — blanco y negro, diagonal
    if (n.contains('COLO'))
      return const _Cfg(
        a: Color(0xFFFFFFFF), b: Color(0xFF111111),
        pat: _Pat.diagonal, abbr: 'CC', ink: Color(0xFF111111),
      );

    // Universidad de Chile — azul y rojo
    if (n.contains('CHILE') || (n.startsWith('U') && n.contains('CHILE')))
      return const _Cfg(
        a: Color(0xFF0B3FA8), b: Color(0xFFCC0000),
        pat: _Pat.horizBot, abbr: 'U',
      );

    // Universidad Católica — azul marino, cruz blanca
    if (n.contains('CAT'))
      return const _Cfg(
        a: Color(0xFF0D2D6B), b: Color(0xFFFFFFFF),
        pat: _Pat.cross, abbr: 'UC',
      );

    // O'Higgins — azul y blanco, mitades verticales
    if (n.contains('HIGGINS'))
      return const _Cfg(
        a: Color(0xFF1565C0), b: Color(0xFFFFFFFF),
        pat: _Pat.vertical, abbr: 'OH', ink: Color(0xFF1565C0),
      );

    // Everton de Viña — celeste y amarillo
    if (n.contains('EVERT'))
      return const _Cfg(
        a: Color(0xFF29B6F6), b: Color(0xFFFFD600),
        pat: _Pat.horizBot, abbr: 'EV', ink: Color(0xFF111111),
      );

    // Palestino — rojo, blanco y verde (tres franjas verticales)
    if (n.contains('PALES'))
      return const _Cfg(
        a: Color(0xFFC62828), b: Color(0xFF2E7D32), c: Color(0xFFFFFFFF),
        pat: _Pat.triVert, abbr: 'PA',
      );

    // Audax Italiano — negro y verde, diagonal
    if (n.contains('AUDAX'))
      return const _Cfg(
        a: Color(0xFF111111), b: Color(0xFF2E7D32),
        pat: _Pat.diagonal, abbr: 'AI',
      );

    // Huachipato — azul y blanco, franja horizontal
    if (n.contains('HUACHI'))
      return const _Cfg(
        a: Color(0xFF1565C0), b: Color(0xFFFFFFFF),
        pat: _Pat.stripeH, abbr: 'H', ink: Color(0xFF1565C0),
      );

    // Coquimbo Unido — rojo y amarillo, diagonal
    if (n.contains('COQUIMBO'))
      return const _Cfg(
        a: Color(0xFFC62828), b: Color(0xFFFFD600),
        pat: _Pat.diagonal, abbr: 'CU', ink: Color(0xFF111111),
      );

    // Ñublense — rojo y negro, diagonal
    if (n.contains('NUBLE') || n.contains('ÑUBLE'))
      return const _Cfg(
        a: Color(0xFFC62828), b: Color(0xFF111111),
        pat: _Pat.diagonal, abbr: 'NB',
      );

    // U. de Concepción — verde y blanco, mitades verticales
    if (n.contains('CONC') && !n.contains('DEP'))
      return const _Cfg(
        a: Color(0xFF2E7D32), b: Color(0xFFFFFFFF),
        pat: _Pat.vertical, abbr: 'UC', ink: Color(0xFF2E7D32),
      );

    // Deportes La Serena — azul y blanco, franja horizontal
    if (n.contains('SERENA'))
      return const _Cfg(
        a: Color(0xFF1565C0), b: Color(0xFFFFFFFF),
        pat: _Pat.stripeH, abbr: 'LS', ink: Color(0xFF1565C0),
      );

    // Deportes Cobresal — naranja (cobre) y negro, diagonal
    if (n.contains('COBRES'))
      return const _Cfg(
        a: Color(0xFFE65100), b: Color(0xFF111111),
        pat: _Pat.diagonal, abbr: 'CB',
      );

    // U. La Calera — naranja y negro, mitad inferior negra
    if (n.contains('CALERA'))
      return const _Cfg(
        a: Color(0xFFE65100), b: Color(0xFF111111),
        pat: _Pat.horizBot, abbr: 'CA',
      );

    // Deportes Concepción — azul y blanco, diagonal
    if (n.contains('CONC') && n.contains('DEP'))
      return const _Cfg(
        a: Color(0xFF1565C0), b: Color(0xFFFFFFFF),
        pat: _Pat.diagonal, abbr: 'DC', ink: Color(0xFF1565C0),
      );

    // Deportes Limache — rojo y blanco, diagonal
    if (n.contains('LIMACHE'))
      return const _Cfg(
        a: Color(0xFFC62828), b: Color(0xFFFFFFFF),
        pat: _Pat.diagonal, abbr: 'LI', ink: Color(0xFFC62828),
      );

    // Fallback genérico
    final abbr = raw.trim().length >= 2
        ? raw.trim().substring(0, 2).toUpperCase()
        : raw.trim().toUpperCase();
    return _Cfg(
      a: const Color(0xFF37474F), b: const Color(0xFF546E7A),
      pat: _Pat.diagonal, abbr: abbr,
    );
  }
}

// ── CustomPainter ─────────────────────────────────────────────────
class _CrestPainter extends CustomPainter {
  final _Cfg cfg;
  const _CrestPainter({required this.cfg});

  @override
  void paint(Canvas canvas, Size size) {
    final r = size.width / 2;
    final center = Offset(r, r);
    final rect = Offset.zero & size;

    // Clip circular
    canvas.save();
    canvas.clipPath(Path()..addOval(rect.inflate(0)));

    // ── Fondo base (color A) ──────────────────────────────────────
    canvas.drawRect(rect, Paint()..color = cfg.a);

    // ── Patrón geométrico ─────────────────────────────────────────
    final pb = Paint()..color = cfg.b;
    final pc = Paint()..color = cfg.c ?? cfg.b;

    switch (cfg.pat) {
      case _Pat.diagonal:
        // Triángulo inferior-izquierdo en color B
        canvas.drawPath(
          Path()
            ..moveTo(0, size.height * 0.45)
            ..lineTo(size.width * 0.55, size.height)
            ..lineTo(0, size.height)
            ..close(),
          pb,
        );
        break;

      case _Pat.horizBot:
        // Mitad inferior en color B
        canvas.drawRect(Rect.fromLTWH(0, r, size.width, r), pb);
        break;

      case _Pat.horizTop:
        // Mitad superior en color B
        canvas.drawRect(Rect.fromLTWH(0, 0, size.width, r), pb);
        break;

      case _Pat.vertical:
        // Mitad derecha en color B
        canvas.drawRect(Rect.fromLTWH(r, 0, r, size.height), pb);
        break;

      case _Pat.cross:
        // Cruz centrada
        final w = r * 0.30;
        final pad = r * 0.15;
        canvas.drawRect(Rect.fromLTWH(r - w / 2, pad, w, size.height - pad * 2), pb);
        canvas.drawRect(Rect.fromLTWH(pad, r - w / 2, size.width - pad * 2, w), pb);
        break;

      case _Pat.triVert:
        // Franja central en color C, franja derecha en color B
        canvas.drawRect(Rect.fromLTWH(size.width / 3, 0, size.width / 3, size.height), pc);
        canvas.drawRect(Rect.fromLTWH(size.width * 2 / 3, 0, size.width / 3, size.height), pb);
        break;

      case _Pat.stripeH:
        // Franja horizontal central en color B
        final sh = r * 0.38;
        canvas.drawRect(Rect.fromLTWH(0, r - sh / 2, size.width, sh), pb);
        break;
    }

    canvas.restore();

    // ── Borde circular sutil ──────────────────────────────────────
    final borderW = (r * 0.07).clamp(1.0, 3.0);
    canvas.drawCircle(
      center,
      r - borderW / 2,
      Paint()
        ..color = Colors.black.withValues(alpha: 0.22)
        ..style = PaintingStyle.stroke
        ..strokeWidth = borderW,
    );

    // ── Abreviación centrada ──────────────────────────────────────
    final chars = cfg.abbr.length;
    final fontSize = chars == 1 ? r * 0.80 : chars == 2 ? r * 0.68 : r * 0.52;

    final tp = TextPainter(
      text: TextSpan(
        text: cfg.abbr,
        style: TextStyle(
          color: cfg.ink,
          fontWeight: FontWeight.w900,
          fontSize: fontSize,
          letterSpacing: chars > 1 ? -0.8 : 0,
          height: 1,
          shadows: const [
            Shadow(color: Color(0x44000000), blurRadius: 3, offset: Offset(0, 1)),
          ],
        ),
      ),
      textDirection: TextDirection.ltr,
    )..layout();

    tp.paint(canvas, Offset(r - tp.width / 2, r - tp.height / 2));
  }

  @override
  bool shouldRepaint(_CrestPainter old) => old.cfg != cfg;
}
