import 'package:flutter/material.dart';
import 'package:intl/intl.dart';
import 'package:provider/provider.dart';

import '../api.dart';
import '../models.dart';
import '../state/app_state.dart';
import 'widgets.dart';

class ExpensesTab extends StatefulWidget {
  const ExpensesTab({super.key});
  @override
  State<ExpensesTab> createState() => _ExpensesTabState();
}

class _ExpensesTabState extends State<ExpensesTab> {
  String _q = '';
  int? _cat;

  @override
  Widget build(BuildContext context) {
    final s = context.watch<AppState>();
    final items = s.expenses.where((e) {
      if (_cat != null && e.categoryId != _cat) return false;
      return _q.isEmpty || e.description.toLowerCase().contains(_q.toLowerCase());
    }).toList();

    return ListView(
      physics: const AlwaysScrollableScrollPhysics(),
      padding: const EdgeInsets.fromLTRB(12, 12, 12, 96),
      children: [
        TextField(
          decoration: const InputDecoration(hintText: 'Search expenses', prefixIcon: Icon(Icons.search)),
          onChanged: (v) => setState(() => _q = v),
        ),
        SizedBox(
          height: 52,
          child: ListView(scrollDirection: Axis.horizontal, children: [
            Padding(
              padding: const EdgeInsets.only(right: 8, top: 8),
              child: ChoiceChip(label: const Text('All'), selected: _cat == null, onSelected: (_) => setState(() => _cat = null)),
            ),
            for (final c in s.categories)
              Padding(
                padding: const EdgeInsets.only(right: 8, top: 8),
                child: ChoiceChip(
                  label: Text(c.name),
                  selected: _cat == c.id,
                  onSelected: (_) => setState(() => _cat = _cat == c.id ? null : c.id),
                ),
              ),
          ]),
        ),
        if (items.isEmpty) const EmptyState(Icons.receipt_long, 'No expenses found for this month.'),
        for (final e in items)
          Dismissible(
            key: ValueKey(e.id),
            direction: DismissDirection.endToStart,
            background: Container(
              color: Theme.of(context).colorScheme.error,
              alignment: Alignment.centerRight,
              padding: const EdgeInsets.only(right: 20),
              child: const Icon(Icons.delete, color: Colors.white),
            ),
            confirmDismiss: (_) async => await showDialog<bool>(
                  context: context,
                  builder: (ctx) => AlertDialog(
                    title: const Text('Delete expense?'),
                    content: Text('${e.description.isEmpty ? 'This expense' : e.description} (${kes(e.amount)}) will be removed.'),
                    actions: [
                      TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
                      FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Delete')),
                    ],
                  ),
                ) ??
                false,
            onDismissed: (_) async {
              try {
                await s.deleteExpense(e.id);
              } on ApiException catch (err) {
                if (context.mounted) snack(context, err.message, error: true);
              }
            },
            child: ListTile(
              leading: CircleAvatar(child: Icon(categoryIcon(e.categoryName))),
              title: Text(e.description.isEmpty ? (e.categoryName ?? 'Expense') : e.description),
              subtitle: Text('${e.categoryName ?? 'Uncategorized'} • ${DateFormat('d MMM').format(e.spentOn)} • ${e.paymentMethod}'),
              trailing: Text(kes(e.amount), style: const TextStyle(fontWeight: FontWeight.w600)),
            ),
          ),
      ],
    );
  }
}
