import 'package:flutter/material.dart';
import 'package:url_launcher/url_launcher.dart';

class LegalScreen extends StatelessWidget {
  const LegalScreen({super.key});

  void _open(String url) => launchUrl(Uri.parse(url), mode: LaunchMode.externalApplication);

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    return Scaffold(
      appBar: AppBar(title: const Text('Privacidad y Términos')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          _LegalCard(
            icon: Icons.privacy_tip_outlined,
            title: 'Política de Privacidad',
            subtitle: 'Cómo recopilamos y usamos tus datos.',
            onTap: () => _open('https://chilean-fantasy.onrender.com/privacy'),
          ),
          const SizedBox(height: 12),
          _LegalCard(
            icon: Icons.gavel_outlined,
            title: 'Términos y Condiciones',
            subtitle: 'Reglas de uso de Fantasy League Chile.',
            onTap: () => _open('https://chilean-fantasy.onrender.com/terms'),
          ),
          const SizedBox(height: 32),
          Center(
            child: Text(
              '© 2026 Fantasy League Chile — Matías Sanhueza',
              style: Theme.of(context).textTheme.bodySmall?.copyWith(
                    color: cs.onSurface.withValues(alpha: 0.4),
                  ),
              textAlign: TextAlign.center,
            ),
          ),
        ],
      ),
    );
  }
}

class _LegalCard extends StatelessWidget {
  final IconData icon;
  final String title;
  final String subtitle;
  final VoidCallback onTap;
  const _LegalCard({
    required this.icon,
    required this.title,
    required this.subtitle,
    required this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    return Card(
      child: ListTile(
        contentPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
        leading: Container(
          width: 44,
          height: 44,
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(12),
            color: cs.primary.withValues(alpha: 0.1),
          ),
          child: Icon(icon, color: cs.primary),
        ),
        title: Text(title, style: const TextStyle(fontWeight: FontWeight.w700)),
        subtitle: Text(subtitle,
            style: TextStyle(color: cs.onSurface.withValues(alpha: 0.6), fontSize: 13)),
        trailing: Icon(Icons.open_in_new, size: 18, color: cs.onSurface.withValues(alpha: 0.4)),
        onTap: onTap,
      ),
    );
  }
}
