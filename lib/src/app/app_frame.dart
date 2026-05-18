import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';

/// En desktop/web, centra la UI en un “marco” con proporción de pantalla.
/// Para móvil, deja pasar el child tal cual.
///
/// Nota: la referencia que compartiste es vertical; por eso usamos 9:16.
/// Si realmente quieres 16:9, cambia a 16 / 9.
class AppFrame extends StatelessWidget {
  final Widget child;
  const AppFrame({super.key, required this.child});

  static const double _portraitAspect = 9 / 16;

  @override
  Widget build(BuildContext context) {
    final platform = defaultTargetPlatform;
    final isDesktop = platform == TargetPlatform.windows ||
        platform == TargetPlatform.macOS ||
        platform == TargetPlatform.linux;

    if (!kIsWeb && !isDesktop) return child;

    final cs = Theme.of(context).colorScheme;
    return ColoredBox(
      color: Colors.black,
      child: Center(
        child: LayoutBuilder(
          builder: (context, c) {
            final maxW = c.maxWidth;
            final maxH = c.maxHeight;

            // Mantener proporción 9:16 dentro del espacio disponible.
            double w = maxW;
            double h = w / _portraitAspect;
            if (h > maxH) {
              h = maxH;
              w = h * _portraitAspect;
            }

            // Evitar que se vea demasiado grande en desktop grande.
            const capWidth = 430.0;
            if (w > capWidth) {
              w = capWidth;
              h = w / _portraitAspect;
            }

            return ClipRRect(
              borderRadius: BorderRadius.circular(26),
              child: Container(
                width: w,
                height: h,
                decoration: BoxDecoration(
                  borderRadius: BorderRadius.circular(26),
                  border: Border.all(
                    color: cs.outline.withValues(alpha: 0.8),
                    width: 1,
                  ),
                ),
                child: child,
              ),
            );
          },
        ),
      ),
    );
  }
}

