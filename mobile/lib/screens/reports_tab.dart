import 'package:fl_chart/fl_chart.dart';
import 'package:flutter/material.dart';
import 'package:intl/intl.dart';
import 'package:provider/provider.dart';

import '../api.dart';
import '../state/app_state.dart';
import 'widgets.dart';

class ReportsTab extends StatefulWidget {
  const ReportsTab({super.key});
  @override
  State<ReportsTab> createState() => _ReportsTabState();
}

class _ReportsTabState extends State<ReportsTab> {
  bool _exporting = false;

  Future<void> _export() async {
    setState(() => _exporting = true);
    try {
      await context.read<AppState>().exportPdf();
    } on ApiException catch (e) {
      if (mounted) snack(context, e.message, error: true);
    } catch (_) {
      if (mounted) snack(context, 'Could not open the PDF.', error: true);
    } finally {
      if (mounted) setState(() => _exporting = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final s = context.watch<AppState>();
    final trend = s.trend;
    final maxY = trend.isEmpty
        ? 1.0
        : trend.map((t) => t.total).reduce((a, b) => a > b ? a : b);
    return ListView(
      physics: const AlwaysScrollableScrollPhysics(),
      padding: const EdgeInsets.all(16),
      children: [
        Text('Last 6 months', style: Theme.of(context).textTheme.titleMedium),
        const SizedBox(height: 16),
        SizedBox(
          height: 240,
          child: trend.isEmpty
              ? const SizedBox()
              : BarChart(BarChartData(
                  maxY: maxY == 0 ? 1 : maxY * 1.2,
                  gridData: const FlGridData(drawVerticalLine: false),
                  borderData: FlBorderData(show: false),
                  titlesData: FlTitlesData(
                    topTitles: const AxisTitles(),
                    rightTitles: const AxisTitles(),
                    leftTitles: AxisTitles(
                      sideTitles: SideTitles(
                        showTitles: true,
                        reservedSize: 44,
                        getTitlesWidget: (v, meta) => Text(
                          NumberFormat.compact().format(v),
                          style: const TextStyle(fontSize: 10),
                        ),
                      ),
                    ),
                    bottomTitles: AxisTitles(
                      sideTitles: SideTitles(
                        showTitles: true,
                        getTitlesWidget: (v, meta) {
                          final i = v.toInt();
                          if (i < 0 || i >= trend.length) {
                            return const SizedBox();
                          }
                          return Padding(
                            padding: const EdgeInsets.only(top: 6),
                            child: Text(
                                DateFormat('MMM').format(
                                    DateTime.parse('${trend[i].month}-01')),
                                style: const TextStyle(fontSize: 11)),
                          );
                        },
                      ),
                    ),
                  ),
                  barGroups: [
                    for (var i = 0; i < trend.length; i++)
                      BarChartGroupData(x: i, barRods: [
                        BarChartRodData(
                          toY: trend[i].total,
                          width: 22,
                          borderRadius: BorderRadius.circular(4),
                          color: trend[i].month == s.month
                              ? Theme.of(context).colorScheme.primary
                              : Theme.of(context)
                                  .colorScheme
                                  .primary
                                  .withValues(alpha: 0.4),
                        ),
                      ]),
                  ],
                )),
        ),
        const SizedBox(height: 24),
        Text('Budget performance',
            style: Theme.of(context).textTheme.titleMedium),
        const SizedBox(height: 8),
        if (s.budgets.isEmpty)
          const Text('No budgets set for this month.')
        else
          for (final b in s.budgets)
            Padding(
                padding: const EdgeInsets.only(bottom: 16),
                child: BudgetBar(b)),
        const SizedBox(height: 16),
        FilledButton.icon(
          onPressed: _exporting ? null : _export,
          icon: _exporting
              ? const SizedBox(
                  width: 18,
                  height: 18,
                  child: CircularProgressIndicator(strokeWidth: 2))
              : const Icon(Icons.picture_as_pdf),
          label: Text(
              'Export ${DateFormat('MMMM yyyy').format(DateTime.parse('${s.month}-01'))} PDF report'),
        ),
      ],
    );
  }
}
