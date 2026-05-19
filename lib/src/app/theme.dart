import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import '../design/tokens.dart';

ThemeData buildTheme() {
  final colorScheme = ColorScheme.fromSeed(
    seedColor: FLC.green,
    brightness: Brightness.dark,
  ).copyWith(
    primary: FLC.green,
    secondary: FLC.blue,
    surface: FLC.surface,
    surfaceContainerHighest: const Color(0xFF131B2E),
    outline: const Color(0xFF1F2A44),
    onSurface: FLC.textPrimary,
  );

  return ThemeData(
    useMaterial3: true,
    colorScheme: colorScheme,
    scaffoldBackgroundColor: FLC.bg,
    fontFamily: 'Inter',

    appBarTheme: const AppBarTheme(
      centerTitle: false,
      backgroundColor: Colors.transparent,
      foregroundColor: FLC.textPrimary,
      elevation: 0,
      scrolledUnderElevation: 0,
      systemOverlayStyle: SystemUiOverlayStyle(
        statusBarBrightness: Brightness.dark,
        statusBarIconBrightness: Brightness.light,
      ),
    ),

    cardTheme: CardThemeData(
      elevation: 0,
      shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(FLC.r22)),
      clipBehavior: Clip.antiAlias,
      color: FLC.surface,
    ),

    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: const Color(0x0AFFFFFF),
      contentPadding:
          const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
      border: OutlineInputBorder(
        borderRadius: BorderRadius.circular(FLC.r14),
        borderSide: const BorderSide(color: Color(0x12FFFFFF)),
      ),
      enabledBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(FLC.r14),
        borderSide: const BorderSide(color: Color(0x12FFFFFF)),
      ),
      focusedBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(FLC.r14),
        borderSide: const BorderSide(color: FLC.green, width: 1.5),
      ),
      hintStyle: const TextStyle(color: FLC.textMuted, fontSize: 14),
    ),

    filledButtonTheme: FilledButtonThemeData(
      style: FilledButton.styleFrom(
        backgroundColor: FLC.green,
        foregroundColor: const Color(0xFF04120A),
        textStyle: const TextStyle(fontWeight: FontWeight.w700, fontSize: 14),
        padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
        shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(FLC.r14)),
        elevation: 0,
      ),
    ),

    outlinedButtonTheme: OutlinedButtonThemeData(
      style: OutlinedButton.styleFrom(
        foregroundColor: FLC.textPrimary,
        side: const BorderSide(color: Color(0x1AFFFFFF)),
        textStyle: const TextStyle(fontWeight: FontWeight.w600, fontSize: 14),
        padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 11),
        shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(FLC.r14)),
      ),
    ),

    listTileTheme: const ListTileThemeData(
      contentPadding: EdgeInsets.symmetric(horizontal: 16, vertical: 4),
    ),

    dividerTheme: const DividerThemeData(
      color: Color(0x1AFFFFFF),
      thickness: 1,
    ),

    chipTheme: ChipThemeData(
      backgroundColor: const Color(0x0AFFFFFF),
      selectedColor: FLC.green.withValues(alpha: 0.2),
      labelStyle: const TextStyle(
          fontWeight: FontWeight.w600, fontSize: 12.5, color: FLC.textPrimary),
      shape:
          RoundedRectangleBorder(borderRadius: BorderRadius.circular(999)),
      side: const BorderSide(color: Color(0x12FFFFFF)),
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
    ),
  );
}
