import 'package:flutter/material.dart';

import '../home/home_screen.dart';
import '../standings/standings_screen.dart';
import '../fixtures/fixtures_screen.dart';
import '../players/players_screen.dart';
import '../team/my_team_screen.dart';

class ShellScreen extends StatefulWidget {
  final int initialIndex;
  const ShellScreen({super.key, this.initialIndex = 0});

  @override
  State<ShellScreen> createState() => _ShellScreenState();
}

class _ShellScreenState extends State<ShellScreen> {
  late int _index;

  static const _tabs = <_TabSpec>[
    _TabSpec(label: 'Inicio', icon: Icons.home_outlined, screen: HomeScreen()),
    _TabSpec(
      label: 'Tabla',
      icon: Icons.leaderboard_outlined,
      screen: StandingsScreen(),
    ),
    _TabSpec(
      label: 'Fechas',
      icon: Icons.calendar_month_outlined,
      screen: FixturesScreen(),
    ),
    _TabSpec(
      label: 'Jugadores',
      icon: Icons.people_alt_outlined,
      screen: PlayersScreen(),
    ),
    _TabSpec(
      label: 'Mi Equipo',
      icon: Icons.shield_outlined,
      screen: MyTeamScreen(),
    ),
  ];

  @override
  void initState() {
    super.initState();
    final max = _tabs.length - 1;
    final idx = widget.initialIndex;
    _index = idx < 0 ? 0 : (idx > max ? max : idx);
  }

  @override
  Widget build(BuildContext context) {
    final tab = _tabs[_index];
    return Scaffold(
      appBar: AppBar(title: Text(tab.label)),
      body: IndexedStack(
        index: _index,
        children: _tabs.map((t) => t.screen).toList(),
      ),
      bottomNavigationBar: NavigationBar(
        selectedIndex: _index,
        onDestinationSelected: (i) => setState(() => _index = i),
        destinations: [
          for (final t in _tabs)
            NavigationDestination(
              icon: Icon(t.icon),
              label: t.label,
            ),
        ],
      ),
    );
  }
}

class _TabSpec {
  final String label;
  final IconData icon;
  final Widget screen;

  const _TabSpec({
    required this.label,
    required this.icon,
    required this.screen,
  });
}

