import 'package:flutter/material.dart';

import '../models.dart';

const chartColors = [
  Color(0xFF0F766E),
  Color(0xFFF59E0B),
  Color(0xFF6366F1),
  Color(0xFFEF4444),
  Color(0xFF10B981),
  Color(0xFFEC4899),
  Color(0xFF3B82F6),
  Color(0xFF8B5CF6),
  Color(0xFF64748B),
];

Color statusColor(String status) => switch (status) {
      'exceeded' => const Color(0xFFDC2626),
      'warning' => const Color(0xFFF59E0B),
      _ => const Color(0xFF16A34A),
    };

IconData categoryIcon(String? name) => switch (name) {
      'Food' => Icons.restaurant,
      'Transport' => Icons.directions_bus,
      'Clothing' => Icons.checkroom,
      'Healthcare' => Icons.local_hospital,
      'Leisure' => Icons.sports_esports,
      'Education' => Icons.school,
      'Airtime & Data' => Icons.phone_android,
      'Rent & Utilities' => Icons.home,
      _ => Icons.category,
    };

class BudgetBar extends StatelessWidget {
  final BudgetStatus b;
  const BudgetBar(this.b, {super.key});

  @override
  Widget build(BuildContext context) {
    final color = statusColor(b.status);
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Row(mainAxisAlignment: MainAxisAlignment.spaceBetween, children: [
        Text(b.categoryName,
            style: const TextStyle(fontWeight: FontWeight.w600)),
        Text('${b.percent.toStringAsFixed(0)}%',
            style: TextStyle(color: color, fontWeight: FontWeight.bold)),
      ]),
      const SizedBox(height: 6),
      ClipRRect(
        borderRadius: BorderRadius.circular(6),
        child: LinearProgressIndicator(
          value: (b.percent / 100).clamp(0.0, 1.0),
          minHeight: 10,
          color: color,
          backgroundColor: color.withValues(alpha: 0.15),
        ),
      ),
      const SizedBox(height: 4),
      Text('${kes(b.spent)} of ${kes(b.limit)}',
          style: Theme.of(context).textTheme.bodySmall),
    ]);
  }
}

class EmptyState extends StatelessWidget {
  final IconData icon;
  final String text;
  const EmptyState(this.icon, this.text, {super.key});
  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.all(32),
        child: Column(children: [
          Icon(icon, size: 56, color: Theme.of(context).colorScheme.outline),
          const SizedBox(height: 8),
          Text(text, textAlign: TextAlign.center),
        ]),
      );
}

void snack(BuildContext context, String msg, {bool error = false}) {
  ScaffoldMessenger.of(context)
    ..hideCurrentSnackBar()
    ..showSnackBar(SnackBar(
      content: Text(msg),
      backgroundColor: error ? Theme.of(context).colorScheme.error : null,
    ));
}
