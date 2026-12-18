import 'package:flutter/material.dart';
import 'package:intl/intl.dart';
import 'package:provider/provider.dart';

import '../state/app_state.dart';
import 'add_expense_screen.dart';
import 'budgets_tab.dart';
import 'dashboard_tab.dart';
import 'expenses_tab.dart';
import 'reports_tab.dart';

class HomeScreen extends StatefulWidget {
  const HomeScreen({super.key});
  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> {
  int _index = 0;
  static const _titles = ['Dashboard', 'Expenses', 'Budgets', 'Reports'];

  @override
  Widget build(BuildContext context) {
    final s = context.watch<AppState>();
    final monthLabel = DateFormat('MMM yyyy').format(DateTime.parse('${s.month}-01'));
    return Scaffold(
      appBar: AppBar(
        title: Text(_titles[_index]),
        actions: [
          IconButton(icon: const Icon(Icons.chevron_left), onPressed: () => s.shiftMonth(-1)),
          Center(child: Text(monthLabel, style: const TextStyle(fontWeight: FontWeight.w600))),
          IconButton(icon: const Icon(Icons.chevron_right), onPressed: () => s.shiftMonth(1)),
          PopupMenuButton<String>(
            onSelected: (v) => v == 'logout' ? s.logout() : null,
            itemBuilder: (_) => [
              PopupMenuItem(enabled: false, child: Text(s.user?.email ?? '')),
              const PopupMenuItem(value: 'logout', child: Text('Log out')),
            ],
          ),
        ],
        bottom: s.loading ? const PreferredSize(preferredSize: Size.fromHeight(2), child: LinearProgressIndicator()) : null,
      ),
      body: RefreshIndicator(
        onRefresh: s.refresh,
        child: IndexedStack(index: _index, children: const [
          DashboardTab(),
          ExpensesTab(),
          BudgetsTab(),
          ReportsTab(),
        ]),
      ),
      floatingActionButton: _index <= 1
          ? FloatingActionButton.extended(
              onPressed: () => Navigator.push(
                  context, MaterialPageRoute(builder: (_) => const AddExpenseScreen())),
              icon: const Icon(Icons.add),
              label: const Text('Add expense'),
            )
          : null,
      bottomNavigationBar: NavigationBar(
        selectedIndex: _index,
        onDestinationSelected: (i) => setState(() => _index = i),
        destinations: const [
          NavigationDestination(icon: Icon(Icons.dashboard_outlined), selectedIcon: Icon(Icons.dashboard), label: 'Home'),
          NavigationDestination(icon: Icon(Icons.receipt_long_outlined), selectedIcon: Icon(Icons.receipt_long), label: 'Expenses'),
          NavigationDestination(icon: Icon(Icons.savings_outlined), selectedIcon: Icon(Icons.savings), label: 'Budgets'),
          NavigationDestination(icon: Icon(Icons.bar_chart_outlined), selectedIcon: Icon(Icons.bar_chart), label: 'Reports'),
        ],
      ),
    );
  }
}
