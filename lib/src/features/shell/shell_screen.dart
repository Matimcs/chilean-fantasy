import 'package:flutter/material.dart';

import '../../app/router.dart';
import '../../services/auth_service.dart';
import '../home/home_screen.dart';
import '../ideal11/ideal11_screen.dart';
import '../leagues/add_league_screen.dart' show AddLeagueScreen;
import '../players/players_screen.dart';

class ShellScreen extends StatefulWidget {
  final int initialIndex;
  const ShellScreen({super.key, this.initialIndex = 0});

  @override
  State<ShellScreen> createState() => _ShellScreenState();
}

class _ShellScreenState extends State<ShellScreen> {
  late int _index;

  static const _tabs = <_TabSpec>[
    _TabSpec(label: 'Inicio',    icon: Icons.home_outlined,          screen: HomeScreen()),
    _TabSpec(label: 'Ligas',     icon: Icons.emoji_events_outlined,  screen: AddLeagueScreen()),
    _TabSpec(label: 'Mercado',   icon: Icons.storefront_outlined,    screen: PlayersScreen()),
    _TabSpec(label: '11 Ideal',  icon: Icons.sports_soccer_outlined, screen: Ideal11Screen()),
  ];

  @override
  void initState() {
    super.initState();
    _index = widget.initialIndex.clamp(0, _tabs.length - 1);
  }

  @override
  Widget build(BuildContext context) {
    final tab = _tabs[_index];

    return Scaffold(
      appBar: AppBar(
        title: Text(tab.label, style: const TextStyle(fontWeight: FontWeight.w700)),
        actions: [
          _NotificationBell(),
          const SizedBox(width: 8),
        ],
      ),
      drawer: _AppDrawer(onTabSelected: (i) => setState(() => _index = i)),
      body: IndexedStack(
        index: _index,
        children: _tabs.map((t) => t.screen).toList(),
      ),
      // Sin barra inferior — la navegación va solo por el Drawer
    );
  }
}

// ─────────────────────────────────────────────
// Drawer lateral
// ─────────────────────────────────────────────

class _AppDrawer extends StatelessWidget {
  final void Function(int) onTabSelected;
  const _AppDrawer({required this.onTabSelected});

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
            // ── Header con avatar (fijo arriba) ────────────────
            Padding(
              padding: const EdgeInsets.fromLTRB(20, 20, 12, 8),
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

            // ── Área scrolleable (items) ────────────────────────
            Expanded(
              child: SingleChildScrollView(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    const SizedBox(height: 4),

                    // Navegación principal
                    _DrawerItem(
                      icon: Icons.home_outlined,
                      label: 'Inicio',
                      onTap: () { Navigator.of(context).pop(); onTabSelected(0); },
                    ),
                    _DrawerItem(
                      icon: Icons.emoji_events_outlined,
                      label: 'Mis ligas',
                      onTap: () { Navigator.of(context).pop(); onTabSelected(1); },
                    ),
                    _DrawerItem(
                      icon: Icons.storefront_outlined,
                      label: 'Mercado',
                      onTap: () { Navigator.of(context).pop(); onTabSelected(2); },
                    ),
                    _DrawerItem(
                      icon: Icons.sports_soccer_outlined,
                      label: '11 Ideal',
                      onTap: () { Navigator.of(context).pop(); onTabSelected(3); },
                    ),
                    _DrawerItem(
                      icon: Icons.calendar_month_outlined,
                      label: 'Calendario',
                      onTap: () {
                        Navigator.of(context).pop();
                        Navigator.of(context).pushNamed(AppRoutes.calendario);
                      },
                    ),

                    const SizedBox(height: 4),
                    Divider(color: cs.outline.withValues(alpha: 0.3)),
                    const SizedBox(height: 4),

                    // Próximamente
                    Padding(
                      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 4),
                      child: Text(
                        'PRÓXIMAMENTE',
                        style: TextStyle(
                          fontSize: 10,
                          fontWeight: FontWeight.w800,
                          letterSpacing: 1.4,
                          color: cs.onSurface.withValues(alpha: 0.35),
                        ),
                      ),
                    ),
                    _DrawerItem(
                      icon: Icons.public_outlined,
                      label: 'Ranking mundial',
                      disabled: true,
                      onTap: () {},
                    ),
                    _DrawerItem(
                      icon: Icons.healing_outlined,
                      label: 'Lesionados',
                      disabled: true,
                      onTap: () {},
                    ),

                    const SizedBox(height: 4),
                    Divider(color: cs.outline.withValues(alpha: 0.3)),
                    const SizedBox(height: 4),

                    // Perfil / ajustes
                    _DrawerItem(
                      icon: Icons.person_outline,
                      label: 'Mi perfil',
                      onTap: () {
                        Navigator.of(context).pop();
                        Navigator.of(context).pushNamed(AppRoutes.profile);
                      },
                    ),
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
                    const SizedBox(height: 8),
                  ],
                ),
              ),
            ),

            // ── Cerrar sesión (fijo abajo) ──────────────────────
            Divider(color: cs.outline.withValues(alpha: 0.5)),
            _DrawerItem(
              icon: Icons.logout,
              label: 'Cerrar sesión',
              color: Colors.redAccent,
              onTap: () async {
                Navigator.of(context).pop();
                await AuthService.instance.signOut();
              },
            ),
            const SizedBox(height: 8),
          ],
        ),
      ),
    );
  }
}

// ─────────────────────────────────────────────
// Avatar
// ─────────────────────────────────────────────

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

// ─────────────────────────────────────────────
// Drawer item
// ─────────────────────────────────────────────

class _DrawerItem extends StatelessWidget {
  final IconData icon;
  final String label;
  final VoidCallback onTap;
  final Color? color;
  final bool disabled;
  const _DrawerItem({
    required this.icon,
    required this.label,
    required this.onTap,
    this.color,
    this.disabled = false,
  });

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    final c = disabled
        ? cs.onSurface.withValues(alpha: 0.3)
        : (color ?? cs.onSurface);
    return ListTile(
      dense: true,
      leading: Icon(icon, color: c, size: 22),
      title: Text(label, style: TextStyle(color: c, fontWeight: FontWeight.w600)),
      onTap: disabled ? null : onTap,
      enabled: !disabled,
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
    return IconButton(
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
            width: 40,
            height: 4,
            decoration: BoxDecoration(
              color: cs.outline,
              borderRadius: BorderRadius.circular(2),
            ),
          ),
          const SizedBox(height: 20),
          Row(
            children: [
              Text(
                'Notificaciones',
                style: Theme.of(context)
                    .textTheme
                    .titleLarge
                    ?.copyWith(fontWeight: FontWeight.w800),
              ),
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
