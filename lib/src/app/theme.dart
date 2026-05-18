import 'package:flutter/material.dart';

ThemeData buildTheme() {
  const neon = Color(0xFF22C55E); // verde neón (semifuturista)
  const bg = Color(0xFF070A0F);
  const surface = Color(0xFF0D1220);
  const outline = Color(0xFF1F2A44);

  final colorScheme = ColorScheme.fromSeed(
    seedColor: neon,
    brightness: Brightness.dark,
  ).copyWith(
    primary: neon,
    surface: surface,
    surfaceContainerHighest: const Color(0xFF131B2E),
    outline: outline,
  );

  return ThemeData(
    useMaterial3: true,
    colorScheme: colorScheme,
    scaffoldBackgroundColor: bg,
    appBarTheme: AppBarTheme(
      centerTitle: false,
      backgroundColor: Colors.transparent,
      foregroundColor: colorScheme.onSurface,
      elevation: 0,
    ),
    cardTheme: CardThemeData(
      elevation: 0,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
      clipBehavior: Clip.antiAlias,
      color: surface,
    ),
    listTileTheme: const ListTileThemeData(
      contentPadding: EdgeInsets.symmetric(horizontal: 16, vertical: 4),
    ),
    dividerTheme: DividerThemeData(
      color: colorScheme.outline.withValues(alpha: 0.6),
      thickness: 1,
    ),
    navigationBarTheme: NavigationBarThemeData(
      backgroundColor: const Color(0xFF0A1020),
      indicatorColor: neon.withValues(alpha: 0.18),
      labelTextStyle: WidgetStatePropertyAll(
        TextStyle(color: colorScheme.onSurface.withValues(alpha: 0.9)),
      ),
    ),
  );
}

