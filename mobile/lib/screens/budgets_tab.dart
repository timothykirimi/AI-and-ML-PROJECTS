import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../api.dart';
import '../state/app_state.dart';
import 'widgets.dart';

class BudgetsTab extends StatelessWidget {
  const BudgetsTab({super.key});

  Future<void> _setBudget(BuildContext context) async {
    final s = context.read<AppState>();
    int? cat;
    final ctrl = TextEditingController();
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setSt) => AlertDialog(
          title: const Text('Set monthly budget'),
          content: Column(mainAxisSize: MainAxisSize.min, children: [
            DropdownButtonFormField<int?>(
              initialValue: cat,
              decoration: const InputDecoration(labelText: 'Applies to'),
              items: [
                const DropdownMenuItem<int?>(
                    value: null, child: Text('Overall (all spending)')),
                for (final c in s.categories)
                  DropdownMenuItem<int?>(value: c.id, child: Text(c.name)),
              ],
              onChanged: (v) => setSt(() => cat = v),
            ),
            const SizedBox(height: 12),
            TextField(
              controller: ctrl,
              keyboardType:
                  const TextInputType.numberWithOptions(decimal: true),
              decoration: const InputDecoration(labelText: 'Limit (KES)'),
            ),
          ]),
          actions: [
            TextButton(
                onPressed: () => Navigator.pop(ctx, false),
                child: const Text('Cancel')),
            FilledButton(
                onPressed: () => Navigator.pop(ctx, true),
                child: const Text('Save')),
          ],
        ),
      ),
    );
    final limit = double.tryParse(ctrl.text);
    if (ok != true || limit == null || limit <= 0) return;
    try {
      await s.saveBudget(cat, limit);
    } on ApiException catch (e) {
      if (context.mounted) snack(context, e.message, error: true);
    }
  }

  Future<void> _addCategory(BuildContext context) async {
    final s = context.read<AppState>();
    final name = TextEditingController(), kw = TextEditingController();
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('New custom category'),
        content: Column(mainAxisSize: MainAxisSize.min, children: [
          TextField(
              controller: name,
              decoration: const InputDecoration(labelText: 'Name')),
          const SizedBox(height: 12),
          TextField(
              controller: kw,
              decoration: const InputDecoration(
                  labelText: 'Keywords (comma separated)',
                  helperText: 'Used for auto-categorization')),
        ]),
        actions: [
          TextButton(
              onPressed: () => Navigator.pop(ctx, false),
              child: const Text('Cancel')),
          FilledButton(
              onPressed: () => Navigator.pop(ctx, true),
              child: const Text('Add')),
        ],
      ),
    );
    if (ok != true || name.text.trim().isEmpty) return;
    try {
      await s.addCategory(name.text.trim(), kw.text.trim());
    } on ApiException catch (e) {
      if (context.mounted) snack(context, e.message, error: true);
    }
  }

  @override
  Widget build(BuildContext context) {
    final s = context.watch<AppState>();
    return ListView(
      physics: const AlwaysScrollableScrollPhysics(),
      padding: const EdgeInsets.all(16),
      children: [
        Row(children: [
          Expanded(
              child: FilledButton.icon(
                  onPressed: () => _setBudget(context),
                  icon: const Icon(Icons.add),
                  label: const Text('Set budget'))),
          const SizedBox(width: 12),
          Expanded(
              child: OutlinedButton.icon(
                  onPressed: () => _addCategory(context),
                  icon: const Icon(Icons.label),
                  label: const Text('New category'))),
        ]),
        const SizedBox(height: 16),
        if (s.budgets.isEmpty)
          const EmptyState(Icons.savings,
              'No budgets for this month.\nSet one to get alerts at 80% and 100%.'),
        for (final b in s.budgets)
          Card(
            child: Padding(
              padding: const EdgeInsets.fromLTRB(16, 12, 4, 12),
              child: Row(children: [
                Expanded(child: BudgetBar(b)),
                IconButton(
                  icon: const Icon(Icons.delete_outline),
                  onPressed: () => s.deleteBudget(b.id).catchError((e) {
                    if (context.mounted) snack(context, '$e', error: true);
                  }),
                ),
              ]),
            ),
          ),
      ],
    );
  }
}
