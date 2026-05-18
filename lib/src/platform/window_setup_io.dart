import 'dart:io';
import 'dart:ui';

import 'package:window_manager/window_manager.dart';

Future<void> setupAppWindow() async {
  if (!(Platform.isWindows || Platform.isLinux || Platform.isMacOS)) return;

  const w = int.fromEnvironment('WINDOW_W', defaultValue: 430);
  const h = int.fromEnvironment('WINDOW_H', defaultValue: 860);

  await windowManager.ensureInitialized();

  const options = WindowOptions(
    title: 'Chilean Fantasy',
    center: true,
    backgroundColor: null,
  );

  await windowManager.waitUntilReadyToShow(options, () async {
    await windowManager.setSize(Size(w.toDouble(), h.toDouble()));
    await windowManager.setMinimumSize(const Size(360, 640));
    await windowManager.show();
    await windowManager.focus();
  });
}

