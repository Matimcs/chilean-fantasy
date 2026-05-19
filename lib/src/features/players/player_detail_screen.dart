import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../app/router.dart';
import '../../domain/models.dart';
import '../../state/fantasy_controller.dart';

class PlayerDetailArgs {
  final Player player;
  const PlayerDetailArgs({required this.player});
}

class PlayerDetailScreen extends StatelessWidget {
  final PlayerDetailArgs args;
  const PlayerDetailScreen({super.key, required this.args});

  @override
  Widget build(BuildContext context) {
    final c = context.watch<FantasyController>();
    final p = args.player;
    final picked = c.isPicked(p);

    return Scaffold(
      appBar: AppBar(
        title: const Text('Jugador'),
      ),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Card(
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    p.name,
                    style: Theme.of(context).textTheme.headlineSmall,
                  ),
                  const SizedBox(height: 6),
                  Text('${p.team.name} · ${_positionLabel(p.position)}'),
                  const SizedBox(height: 12),
                  Row(
                    children: [
                      _StatChip(label: 'Precio', value: '\$${p.price.toStringAsFixed(2)}M'),
                      const SizedBox(width: 8),
                      _StatChip(label: 'Puntos', value: '${p.points}'),
                    ],
                  ),
                ],
              ),
            ),
          ),
          const SizedBox(height: 12),
          Card(
            child: ListTile(
              leading: const Icon(Icons.info_outline),
              title: const Text('Presupuesto'),
              subtitle: Text(
                'Disponible: \$${c.remaining.toStringAsFixed(2)}M · Gastado: \$${c.spent.toStringAsFixed(2)}M · Total: ${c.budget}',
              ),
            ),
          ),
          const SizedBox(height: 12),
          FilledButton.icon(
            onPressed: c.canPick(p) || picked ? () => c.togglePick(p) : null,
            icon: Icon(picked ? Icons.remove : Icons.add),
            label: Text(picked ? 'Quitar de mi equipo' : 'Agregar a mi equipo'),
          ),
          const SizedBox(height: 8),
          TextButton(
            onPressed: () => Navigator.of(context).popUntil(
              (route) => route.settings.name == AppRoutes.shell,
            ),
            child: const Text('Volver'),
          ),
        ],
      ),
    );
  }

  String _positionLabel(PlayerPosition p) {
    switch (p) {
      case PlayerPosition.arquero:
        return 'Arquero';
      case PlayerPosition.defensa:
        return 'Defensa';
      case PlayerPosition.volante:
        return 'Volante';
      case PlayerPosition.delantero:
        return 'Delantero';
    }
  }
}

class _StatChip extends StatelessWidget {
  final String label;
  final String value;
  const _StatChip({required this.label, required this.value});

  @override
  Widget build(BuildContext context) {
    return Chip(
      label: Text('$label: $value'),
    );
  }
}

