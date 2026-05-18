import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../app/router.dart';
import '../../domain/models.dart';
import '../../state/fantasy_controller.dart';
import 'player_detail_screen.dart';

class PlayersScreen extends StatefulWidget {
  const PlayersScreen({super.key});

  @override
  State<PlayersScreen> createState() => _PlayersScreenState();
}

class _PlayersScreenState extends State<PlayersScreen> {
  String _query = '';
  PlayerPosition? _filterPosition;

  @override
  Widget build(BuildContext context) {
    final c = context.watch<FantasyController>();
    if (c.isLoading && c.players.isEmpty) {
      return const Center(child: CircularProgressIndicator());
    }
    if (c.errorMessage != null) {
      return Center(child: Text(c.errorMessage!));
    }

    final q = _query.trim().toLowerCase();
    final source = c.marketPlayers.isNotEmpty ? c.marketPlayers : c.players;
    final list = source.where((p) {
      final matchesQuery = q.isEmpty || p.name.toLowerCase().contains(q);
      final matchesPos = _filterPosition == null || p.position == _filterPosition;
      return matchesQuery && matchesPos;
    }).toList()
      ..sort((a, b) => b.points.compareTo(a.points));

    return Column(
      children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 12, 16, 8),
          child: TextField(
            decoration: const InputDecoration(
              prefixIcon: Icon(Icons.search),
              hintText: 'Buscar jugador...',
              border: OutlineInputBorder(),
            ),
            onChanged: (v) => setState(() => _query = v),
          ),
        ),
        SingleChildScrollView(
          scrollDirection: Axis.horizontal,
          padding: const EdgeInsets.symmetric(horizontal: 16),
          child: Row(
            children: [
              ChoiceChip(
                label: const Text('Todos'),
                selected: _filterPosition == null,
                onSelected: (_) => setState(() => _filterPosition = null),
              ),
              const SizedBox(width: 8),
              for (final pos in PlayerPosition.values) ...[
                ChoiceChip(
                  label: Text(_positionLabel(pos)),
                  selected: _filterPosition == pos,
                  onSelected: (_) => setState(() => _filterPosition = pos),
                ),
                const SizedBox(width: 8),
              ],
            ],
          ),
        ),
        const SizedBox(height: 8),
        Expanded(
          child: RefreshIndicator(
            onRefresh: c.loadInitial,
            child: ListView.separated(
              itemCount: list.length,
              separatorBuilder: (_, __) => const Divider(height: 1),
              itemBuilder: (context, index) {
                final p = list[index];
                final picked = c.isPicked(p);
                return ListTile(
                  title: Text(p.name),
                  subtitle: Text(
                    '${p.team.shortName} · ${_positionLabel(p.position)} · Precio ${p.price}',
                  ),
                  trailing: Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      Text('${p.points}'),
                      const SizedBox(width: 8),
                      Icon(
                        picked ? Icons.check_circle : Icons.add_circle_outline,
                        color: picked
                            ? Theme.of(context).colorScheme.primary
                            : null,
                      ),
                    ],
                  ),
                  onTap: () => Navigator.of(context).pushNamed(
                    AppRoutes.playerDetail,
                    arguments: PlayerDetailArgs(player: p),
                  ),
                );
              },
            ),
          ),
        ),
      ],
    );
  }

  String _positionLabel(PlayerPosition p) {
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

