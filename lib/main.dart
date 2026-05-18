import 'package:flutter/material.dart';
import 'package:intl/date_symbol_data_local.dart';
import 'package:intl/intl.dart';

import 'src/app/app.dart';
import 'src/platform/window_setup.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  Intl.defaultLocale = 'es_CL';
  await initializeDateFormatting('es_CL', null);
  await setupAppWindow();
  runApp(const ChileanFantasyApp());
}

