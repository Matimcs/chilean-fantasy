import 'package:flutter/material.dart';
import 'package:intl/intl.dart';
import 'package:provider/provider.dart';

import '../../state/fantasy_controller.dart';

class FixturesScreen extends StatefulWidget {
  const FixturesScreen({super.key});

  @override
  State<FixturesScreen> createState() => _FixturesScreenState();
}

class _FixturesScreenState extends State<FixturesScreen> {
  int? _selectedRound;

  @override
  Widget build(BuildContext context) {
    final c = context.watch<FantasyController>();
    if (c.isLoading && c.fixtures.isEmpty) {
      return const Center(child: CircularProgressIndicator());
    }
    if (c.errorMessage != null) {
      return Center(child: Text(c.errorMessage!));
    }

    final rounds = c.rounds;
    _selectedRound ??= rounds.isEmpty ? 1 : rounds.last;
    final fixtures = c.fixturesForRound(_selectedRound!);

    return RefreshIndicator(
      onRefresh: c.loadInitial,
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: [
              for (final r in rounds)
                ChoiceChip(
                  label: Text('Fecha $r'),
                  selected: r == _selectedRound,
                  onSelected: (_) => setState(() => _selectedRound = r),
                ),
            ],
          ),
          const SizedBox(height: 12),
          if (fixtures.isEmpty)
            const Padding(
              padding: EdgeInsets.only(top: 24),
              child: Center(child: Text('No hay partidos para esta fecha.')),
            ),
          for (final f in fixtures) ...[
            Card(
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      '${f.home.name} vs ${f.away.name}',
                      style: Theme.of(context).textTheme.titleMedium,
                    ),
                    const SizedBox(height: 6),
                    Row(
                      children: [
                        Icon(
                          f.isPlayed
                              ? Icons.sports_soccer
                              : Icons.schedule_outlined,
                          size: 18,
                        ),
                        const SizedBox(width: 8),
                        Text(
                          DateFormat('EEE d MMM · HH:mm', 'es_CL')
                              .format(f.kickoff),
                        ),
                        const Spacer(),
                        _ScorePill(
                          text: f.isPlayed
                              ? '${f.homeGoals}-${f.awayGoals}'
                              : '—',
                        ),
                      ],
                    ),
                  ],
                ),
              ),
            ),
            const SizedBox(height: 8),
          ],
        ],
      ),
    );
  }
}

class _ScorePill extends StatelessWidget {
  final String text;
  const _ScorePill({required this.text});

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
      decoration: BoxDecoration(
        color: Theme.of(context).colorScheme.surfaceContainerHighest,
        borderRadius: BorderRadius.circular(999),
      ),
      child: Text(
        text,
        style: Theme.of(context).textTheme.labelLarge,
      ),
    );
  }
}

