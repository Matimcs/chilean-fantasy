import 'package:flutter/material.dart';
import 'package:supabase_flutter/supabase_flutter.dart';

import '../../app/router.dart';
import '../../services/auth_service.dart';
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
    _TabSpec(label: 'Tabla', icon: Icons.leaderboard_outlined, screen: StandingsScreen()),
    _TabSpec(label: 'Fechas', icon: Icons.calendar_month_outlined, screen: FixturesScreen()),
    _TabSpec(label: 'Jugadores', icon: Icons.people_alt_outlined, screen: PlayersScreen()),
    _TabSpec(label: 'Mi Equipo', icon: Icons.shield_outlined, screen: MyTeamScreen()),
  ];

  @override
  void initState() {
    super.initState();
    final idx = widget.initialIndex.clamp(0, _tabs.length - 1);
    _index = idx;
  }

  void _goTo(int i) {
    setState(() => _index = i);
    Navigator.of(context).pop(); // cierra drawer
  }

  Future<void> _signOut() async {
    Navigator.of(context).pop();
    await AuthService.instance.signOut();
    // app.dart escucha onAuthStateChange y navega a landing
  }

  @override
  Widget build(BuildContext context) {
    final tab = _tabs[_index];
    final cs = Theme.of(context).colorScheme;

    return Scaffold(
      appBar: AppBar(
        title: Text(tab.label, style: const TextStyle(fontWeight: FontWeight.w700)),
        // Hamburger abre el drawer automáticamente
        actions: [
          _NotificationBell(),
          const SizedBox(width: 8),
        ],
      ),
      drawer: const _AppDrawer(),
      body: IndexedStack(
        index: _index,
        children: _tabs.map((t) => t.screen).toList(),
      ),
      bottomNavigationBar: NavigationBar(
        selectedIndex: _index,
        onDestinationSelected: (i) => setState(() => _index = i),
        destinations: [
          for (final t in _tabs)
            NavigationDestination(icon: Icon(t.icon), label: t.label),
        ],
      ),
    );
  }
}

// ─────────────────────────────────────────────
// Drawer lateral
// ─────────────────────────────────────────────

class _AppDrawer extends StatelessWidget {
  const _AppDrawer();

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    final user = AuthService.instance.currentUser;
    final email = user?.email ?? '';
    final name = user?.userMetadata?['full_name'] as String? ??
        user?.userMetadata?['name'] as String? ??
        email.split('@').first;
    final avatar = user?.userMetadata?['avatar_url'] as String?;

    return Drawer(
      backgroundColor: const Color(0xFF0A1020),
      child: SafeArea(
        child: Column(
          children: [
            // ── Header con avatar ──────────────────────────────
            Padding(
              padding: const EdgeInsets.fromLTRB(20, 24, 20, 8),
              child: Row(
                children: [
                  _Avatar(url: avatar, name: name),
                  const SizedBox(width: 14),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          name,
                          style: const TextStyle(
                            fontWeight: FontWeight.w700,
                            fontSize: 16,
                          ),
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                        ),
                        if (email.isNotEmpty)
                          Text(
                            email,
                            style: TextStyle(
                              fontSize: 12,
                              color: cs.onSurface.withValues(alpha: 0.5),
                            ),
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis,
                          ),
                      ],
                    ),
                  ),
                  // Botón editar perfil
                  IconButton(
                    icon: Icon(Icons.edit_outlined, size: 18, color: cs.primary),
                    tooltip: 'Editar perfil',
                    onPressed: () {
                      Navigator.of(context).pop();
                      Navigator.of(context).pushNamed(AppRoutes.profile);
                    },
                  ),
                ],
              ),
            ),

            Divider(color: cs.outline.withValues(alpha: 0.5)),
            const SizedBox(height: 8),

            // ── Items de navegación ────────────────────────────
            _DrawerItem(
              icon: Icons.home_outlined,
              label: 'Inicio',
              onTap: () {
                Navigator.of(context).pop();
                // El shell ya maneja el índice via bottomNav
              },
            ),
            _DrawerItem(
              icon: Icons.emoji_events_outlined,
              label: 'Mis ligas',
              onTap: () {
                Navigator.of(context).pop();
                Navigator.of(context).pushNamed(AppRoutes.addLeague);
              },
            ),
            _DrawerItem(
              icon: Icons.person_outline,
              label: 'Mi perfil',
              onTap: () {
                Navigator.of(context).pop();
                Navigator.of(context).pushNamed(AppRoutes.profile);
              },
            ),

            const SizedBox(height: 8),
            Divider(color: cs.outline.withValues(alpha: 0.5)),
            const SizedBox(height: 8),

            _DrawerItem(
              icon: Icons.help_outline,
              label: 'Soporte y ayuda',
              onTap: () {
                Navigator.of(context).pop();
                Navigator.of(context).pushNamed(AppRoutes.support);
              },
            ),
            _DrawerItem(
              icon: Icons.privacy_tip_outlined,
              label: 'Privacidad y Términos',
              onTap: () {
                Navigator.of(context).pop();
                Navigator.of(context).pushNamed(AppRoutes.legal);
              },
            ),

            const Spacer(),
            Divider(color: cs.outline.withValues(alpha: 0.5)),

            // ── Cerrar sesión ──────────────────────────────────
            _DrawerItem(
              icon: Icons.logout,
              label: 'Cerrar sesión',
              color: Colors.redAccent,
              onTap: () async {
                Navigator.of(context).pop();
                await AuthService.instance.signOut();
              },
            ),
            const SizedBox(height: 12),
          ],
        ),
      ),
    );
  }
}

class _Avatar extends StatelessWidget {
  final String? url;
  final String name;
  const _Avatar({this.url, required this.name});

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    final initials = name.isNotEmpty ? name[0].toUpperCase() : '?';
    return CircleAvatar(
      radius: 26,
      backgroundColor: cs.primary.withValues(alpha: 0.2),
      backgroundImage: url != null ? NetworkImage(url!) : null,
      child: url == null
          ? Text(initials,
              style: TextStyle(
                color: cs.primary,
                fontWeight: FontWeight.w700,
                fontSize: 18,
              ))
          : null,
    );
  }
}

class _DrawerItem extends StatelessWidget {
  final IconData icon;
  final String label;
  final VoidCallback onTap;
  final Color? color;
  const _DrawerItem({
    required this.icon,
    required this.label,
    required this.onTap,
    this.color,
  });

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    final c = color ?? cs.onSurface;
    return ListTile(
      leading: Icon(icon, color: c, size: 22),
      title: Text(label, style: TextStyle(color: c, fontWeight: FontWeight.w600)),
      onTap: onTap,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
      horizontalTitleGap: 8,
    );
  }
}

// ─────────────────────────────────────────────
// Campanita de notificaciones
// ─────────────────────────────────────────────

class _NotificationBell extends StatelessWidget {
  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    // Por ahora sin notificaciones reales — badge oculto
    return Stack(
      alignment: Alignment.center,
      children: [
        IconButton(
          icon: const Icon(Icons.notifications_outlined),
          tooltip: 'Notificaciones',
          onPressed: () {
            showModalBottomSheet(
              context: context,
              backgroundColor: const Color(0xFF0D1220),
              shape: const RoundedRectangleBorder(
                borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
              ),
              builder: (_) => const _NotificationsSheet(),
            );
          },
        ),
        // Badge (se muestra cuando haya notifs)
        // Positioned(
        //   top: 8, right: 8,
        //   child: Container(width:8,height:8,
        //     decoration: BoxDecoration(color: Colors.redAccent, shape: BoxShape.circle)),
        // ),
      ],
    );
  }
}

class _NotificationsSheet extends StatelessWidget {
  const _NotificationsSheet();

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    return Padding(
      padding: const EdgeInsets.fromLTRB(20, 16, 20, 32),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          Container(
            width: 40, height: 4,
            decoration: BoxDecoration(
              color: cs.outline,
              borderRadius: BorderRadius.circular(2),
            ),
          ),
          const SizedBox(height: 20),
          Row(
            children: [
              Text('Notificaciones',
                  style: Theme.of(context)
                      .textTheme
                      .titleLarge
                      ?.copyWith(fontWeight: FontWeight.w800)),
            ],
          ),
          const SizedBox(height: 32),
          Icon(Icons.notifications_none_outlined,
              size: 48, color: cs.onSurface.withValues(alpha: 0.3)),
          const SizedBox(height: 12),
          Text(
            'Sin notificaciones por ahora',
            style: TextStyle(color: cs.onSurface.withValues(alpha: 0.5)),
          ),
          const SizedBox(height: 32),
        ],
      ),
    );
  }
}

// ─────────────────────────────────────────────
// Tab spec
// ─────────────────────────────────────────────

class _TabSpec {
  final String label;
  final IconData icon;
  final Widget screen;
  const _TabSpec({required this.label, required this.icon, required this.screen});
}
