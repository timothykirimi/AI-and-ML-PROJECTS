import 'package:fl_chart/fl_chart.dart';
import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../models.dart';
import '../state/app_state.dart';
import 'widgets.dart';

class DashboardTab extends StatelessWidget {
  const DashboardTab({super.key});

  @override
  Widget build(BuildContext context) {
    final s = context.watch<AppState>();
    final sum = s.summary;
    final alerts = s.budgets.where((b) => b.status != 'ok').toList();
    return ListView(
      physics: const AlwaysScrollableScrollPhysics(),
      padding: const EdgeInsets.fromLTRB(16, 16, 16, 96),
      children: [
        if (s.error != null)
          Card(
              color: Theme.of(context).colorScheme.errorContainer,
              child: ListTile(title: Text(s.error!))),
        Card(
          color: Theme.of(context).colorScheme.primaryContainer,
          child: Padding(
            padding: const EdgeInsets.all(20),
            child:
                Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              const Text('Spent this month'),
              const SizedBox(height: 4),
              Text(kes(sum?.total ?? 0),
                  style: Theme.of(context)
                      .textTheme
                      .headlineMedium
                      ?.copyWith(fontWeight: FontWeight.bold)),
              Text('${s.expenses.length} transactions'),
            ]),
          ),
        ),
        for (final a in alerts)
          Card(
            color: statusColor(a.status).withValues(alpha: 0.12),
            child: ListTile(
              leading: Icon(
                  a.status == 'exceeded' ? Icons.error : Icons.warning_amber,
                  color: statusColor(a.status)),
              title: Text(a.status == 'exceeded'
                  ? '${a.categoryName} budget exceeded'
                  : '${a.categoryName} budget almost used'),
              subtitle: Text(
                  '${a.percent.toStringAsFixed(0)}% — ${kes(a.spent)} of ${kes(a.limit)}'),
            ),
          ),
        const SizedBox(height: 8),
        Text('Spending by category',
            style: Theme.of(context).textTheme.titleMedium),
        const SizedBox(height: 8),
        if (sum == null || sum.byCategory.isEmpty)
          const EmptyState(Icons.pie_chart_outline,
              'No expenses this month yet.\nTap “Add expense” to start tracking.')
        else ...[
          SizedBox(
            height: 220,
            child: PieChart(PieChartData(
              sectionsSpace: 2,
              centerSpaceRadius: 50,
              sections: [
                for (var i = 0; i < sum.byCategory.length; i++)
                  PieChartSectionData(
                    value: sum.byCategory[i].total,
                    color: chartColors[i % chartColors.length],
                    title: sum.byCategory[i].percent >= 6
                        ? '${sum.byCategory[i].percent.toStringAsFixed(0)}%'
                        : '',
                    radius: 60,
                    titleStyle: const TextStyle(
                        color: Colors.white, fontWeight: FontWeight.bold),
                  ),
              ],
            )),
          ),
          const SizedBox(height: 8),
          for (var i = 0; i < sum.byCategory.length; i++)
            ListTile(
              dense: true,
              leading: CircleAvatar(
                  radius: 6,
                  backgroundColor: chartColors[i % chartColors.length]),
              title: Text(sum.byCategory[i].name),
              trailing: Text(kes(sum.byCategory[i].total),
                  style: const TextStyle(fontWeight: FontWeight.w600)),
            ),
        ],
      ],
    );
  }
}
