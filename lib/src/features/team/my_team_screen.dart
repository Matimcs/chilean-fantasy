import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../domain/models.dart';
import '../../state/fantasy_controller.dart';

class MyTeamScreen extends StatelessWidget {
  const MyTeamScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final c = context.watch<FantasyController>();
    final team = c.myTeam;
    if (c.isLoading && team == null) {
      return const Center(child: CircularProgressIndicator());
    }
    if (c.errorMessage != null) {
      return Center(child: Text(c.errorMessage!));
    }
    if (team == null) {
      return const Center(child: Text('Aún no hay equipo.'));
    }

    final picks = List<Player>.from(team.picks)
      ..sort((a, b) => a.position.index.compareTo(b.position.index));

    return RefreshIndicator(
      onRefresh: c.loadInitial,
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Card(
            child: ListTile(
              leading: const Icon(Icons.shield_outlined),
              title: Text(team.name),
              subtitle: Text(
                'Puntos: ${c.myPoints} · Gastado: \$${c.spent.toStringAsFixed(2)}M · Disponible: \$${c.remaining.toStringAsFixed(2)}M',
              ),
            ),
          ),
          const SizedBox(height: 12),
          Text(
            'Plantilla (${picks.length}/${FantasyController.maxSquadSize})',
            style: Theme.of(context).textTheme.titleMedium,
          ),
          const SizedBox(height: 8),
          if (picks.isEmpty)
            const Padding(
              padding: EdgeInsets.only(top: 16),
              child: Center(child: Text('Aún no seleccionas jugadores.')),
            ),
          for (final p in picks) ...[
            Card(
              child: ListTile(
                title: Text(p.name),
                subtitle: Text(
                  '${p.team.shortName} · ${_pos(p.position)} · \$${p.price.toStringAsFixed(2)}M · Pts ${p.points}',
                ),
                trailing: IconButton(
                  tooltip: 'Quitar',
                  icon: const Icon(Icons.close),
                  onPressed: () => c.togglePick(p),
                ),
              ),
            ),
            const SizedBox(height: 8),
          ],
        ],
      ),
    );
  }

  String _pos(PlayerPosition p) {
    switch (p) {
      case PlayerPosition.arquero:
        return 'POR';
      case PlayerPosition.defensa:
        return 'DEF';
      case PlayerPosition.volante:
        return 'MED';
      case PlayerPosition.delantero:
        return 'DEL';
    }
  }
}

