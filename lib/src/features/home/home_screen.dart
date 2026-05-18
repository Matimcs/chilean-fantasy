import 'package:flutter/material.dart';
import 'package:intl/intl.dart';
import 'package:provider/provider.dart';

import '../../state/fantasy_controller.dart';

class HomeScreen extends StatelessWidget {
  const HomeScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final c = context.watch<FantasyController>();
    if (c.isLoading && c.fixtures.isEmpty) {
      return const Center(child: CircularProgressIndicator());
    }
    if (c.errorMessage != null) {
      return _ErrorState(message: c.errorMessage!);
    }

    final next = c.fixtures
        .where((f) => !f.isPlayed)
        .toList()
      ..sort((a, b) => a.kickoff.compareTo(b.kickoff));
    final nextFixture = next.isEmpty ? null : next.first;

    return RefreshIndicator(
      onRefresh: c.loadInitial,
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          _SummaryCard(
            title: 'Mi equipo',
            subtitle: 'Puntos: ${c.myPoints} · Presupuesto: ${c.remaining}',
            icon: Icons.shield_outlined,
          ),
          const SizedBox(height: 12),
          _SummaryCard(
            title: 'Mercado',
            subtitle: '${c.players.length} jugadores disponibles',
            icon: Icons.storefront_outlined,
          ),
          const SizedBox(height: 12),
          Card(
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    'Próximo partido',
                    style: Theme.of(context).textTheme.titleMedium,
                  ),
                  const SizedBox(height: 12),
                  if (nextFixture == null)
                    const Text('No hay partidos próximos.'),
                  if (nextFixture != null) ...[
                    Text(
                      '${nextFixture.home.name} vs ${nextFixture.away.name}',
                      style: Theme.of(context).textTheme.titleLarge,
                    ),
                    const SizedBox(height: 4),
                    Text(
                      DateFormat('EEE d MMM · HH:mm', 'es_CL')
                          .format(nextFixture.kickoff),
                      style: Theme.of(context).textTheme.bodyMedium,
                    ),
                    const SizedBox(height: 8),
                    Text(
                      'Fecha ${nextFixture.round}',
                      style: Theme.of(context).textTheme.bodySmall,
                    ),
                  ],
                ],
              ),
            ),
          ),
          const SizedBox(height: 12),
          Text(
            'Tip rápido: toca un jugador para ver detalle y agregarlo a tu equipo.',
            style: Theme.of(context).textTheme.bodySmall,
          ),
        ],
      ),
    );
  }
}

class _SummaryCard extends StatelessWidget {
  final String title;
  final String subtitle;
  final IconData icon;

  const _SummaryCard({
    required this.title,
    required this.subtitle,
    required this.icon,
  });

  @override
  Widget build(BuildContext context) {
    return Card(
      child: ListTile(
        leading: Icon(icon),
        title: Text(title),
        subtitle: Text(subtitle),
      ),
    );
  }
}

class _ErrorState extends StatelessWidget {
  final String message;
  const _ErrorState({required this.message});

  @override
  Widget build(BuildContext context) {
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Text(
          message,
          textAlign: TextAlign.center,
        ),
      ),
    );
  }
}

