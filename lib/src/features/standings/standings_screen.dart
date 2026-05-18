import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../state/fantasy_controller.dart';

class StandingsScreen extends StatelessWidget {
  const StandingsScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final c = context.watch<FantasyController>();
    if (c.isLoading && c.standings.isEmpty) {
      return const Center(child: CircularProgressIndicator());
    }
    if (c.errorMessage != null) {
      return Center(child: Text(c.errorMessage!));
    }

    return RefreshIndicator(
      onRefresh: c.loadInitial,
      child: ListView.separated(
        padding: const EdgeInsets.symmetric(vertical: 8),
        itemCount: c.standings.length,
        separatorBuilder: (_, __) => const Divider(height: 1),
        itemBuilder: (context, index) {
          final row = c.standings[index];
          return ListTile(
            leading: _TeamLogo(rank: index + 1, logoUrl: row.team.logoUrl),
            title: Text(row.team.name),
            subtitle: Text(
              'PJ ${row.played} · DG ${row.goalDifference} (${row.goalsFor}-${row.goalsAgainst})',
            ),
            trailing: Column(
              mainAxisAlignment: MainAxisAlignment.center,
              crossAxisAlignment: CrossAxisAlignment.end,
              children: [
                Text(
                  '${row.points} pts',
                  style: Theme.of(context).textTheme.titleMedium,
                ),
                Text(
                  '${row.wins}-${row.draws}-${row.losses}',
                  style: Theme.of(context).textTheme.bodySmall,
                ),
              ],
            ),
          );
        },
      ),
    );
  }
}

class _TeamLogo extends StatelessWidget {
  final int rank;
  final String? logoUrl;
  const _TeamLogo({required this.rank, required this.logoUrl});

  @override
  Widget build(BuildContext context) {
    final url = logoUrl;
    if (url == null || url.trim().isEmpty) {
      return CircleAvatar(child: Text('$rank'));
    }
    return CircleAvatar(
      backgroundColor: Theme.of(context).colorScheme.surfaceContainerHighest,
      child: ClipOval(
        child: Image.network(
          url,
          width: 32,
          height: 32,
          fit: BoxFit.cover,
          errorBuilder: (_, __, ___) => Text('$rank'),
        ),
      ),
    );
  }
}
