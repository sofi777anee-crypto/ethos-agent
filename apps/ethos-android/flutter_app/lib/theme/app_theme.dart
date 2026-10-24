import 'package:flutter/material.dart';

abstract final class EthosColors {
  static const ink = Color(0xFF171A21);
  static const canvas = Color(0xFFF7F8FC);
  static const surface = Color(0xFFFFFFFF);
  static const raised = Color(0xFFF1F3F8);
  static const border = Color(0xFFDCE1EA);
  static const muted = Color(0xFF687386);
  static const accent = Color(0xFF7564E8);
  static const accentStrong = Color(0xFF5D4BD6);
  static const mint = Color(0xFF168A72);
  static const text = ink;
}

abstract final class EthosTheme {
  static ThemeData get light {
    final scheme = ColorScheme.fromSeed(
      seedColor: EthosColors.accent,
      brightness: Brightness.light,
      primary: EthosColors.accentStrong,
      secondary: EthosColors.mint,
      surface: EthosColors.surface,
    );
    return ThemeData(
      useMaterial3: true,
      colorScheme: scheme,
      scaffoldBackgroundColor: EthosColors.canvas,
      appBarTheme: const AppBarTheme(
        backgroundColor: EthosColors.canvas,
        foregroundColor: EthosColors.text,
        centerTitle: false,
        elevation: 0,
        surfaceTintColor: Colors.transparent,
      ),
      cardTheme: CardThemeData(
        color: EthosColors.surface,
        elevation: 0,
        margin: EdgeInsets.zero,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(20),
          side: const BorderSide(color: EthosColors.border),
        ),
      ),
      inputDecorationTheme: InputDecorationTheme(
        filled: true,
        fillColor: EthosColors.surface,
        border: OutlineInputBorder(
          borderRadius: BorderRadius.circular(16),
          borderSide: const BorderSide(color: EthosColors.border),
        ),
        enabledBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(16),
          borderSide: const BorderSide(color: EthosColors.border),
        ),
        focusedBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(16),
          borderSide: const BorderSide(
            color: EthosColors.accentStrong,
            width: 1.5,
          ),
        ),
      ),
      navigationBarTheme: const NavigationBarThemeData(
        backgroundColor: EthosColors.surface,
        indicatorColor: Color(0xFFEAE7FF),
        labelBehavior: NavigationDestinationLabelBehavior.alwaysShow,
        elevation: 0,
      ),
      snackBarTheme: SnackBarThemeData(
        behavior: SnackBarBehavior.floating,
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
      ),
      dividerColor: EthosColors.border,
      textTheme: const TextTheme(
        headlineSmall: TextStyle(
          color: EthosColors.text,
          fontWeight: FontWeight.w700,
        ),
        titleLarge: TextStyle(
          color: EthosColors.text,
          fontWeight: FontWeight.w700,
        ),
        titleMedium: TextStyle(
          color: EthosColors.text,
          fontWeight: FontWeight.w600,
        ),
        bodyLarge: TextStyle(color: EthosColors.text),
        bodyMedium: TextStyle(color: EthosColors.text),
        bodySmall: TextStyle(color: EthosColors.muted),
      ),
    );
  }
}
