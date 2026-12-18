import 'dart:async';

import 'package:flutter/material.dart';
import 'package:intl/intl.dart';
import 'package:provider/provider.dart';

import '../api.dart';
import '../state/app_state.dart';
import 'widgets.dart';

class AddExpenseScreen extends StatefulWidget {
  const AddExpenseScreen({super.key});
  @override
  State<AddExpenseScreen> createState() => _AddExpenseScreenState();
}

class _AddExpenseScreenState extends State<AddExpenseScreen> {
  final _form = GlobalKey<FormState>();
  final _amount = TextEditingController();
  final _desc = TextEditingController();
  final _mpesaNumber = TextEditingController();
  final _otherDetails = TextEditingController();
  int? _categoryId; // null => let the server auto-categorize
  String _method = 'cash';
  String _gateway = 'stripe';
  String? _mpesaRef;
  DateTime _date = DateTime.now();
  String? _suggestion;
  bool _saving = false;
  bool _checkoutLoading = false;
  bool _mpesaLoading = false;
  Timer? _debounce;

  @override
  void dispose() {
    _debounce?.cancel();
    _amount.dispose();
    _desc.dispose();
    _mpesaNumber.dispose();
    _otherDetails.dispose();
    super.dispose();
  }

  void _onDescChanged(String v) {
    _debounce?.cancel();
    _debounce = Timer(const Duration(milliseconds: 500), () async {
      try {
        final name = await context.read<AppState>().suggestCategory(v);
        if (mounted) setState(() => _suggestion = name);
      } catch (_) {}
    });
  }

  Future<void> _pasteSms() async {
    final ctrl = TextEditingController();
    final text = await showDialog<String>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Paste M-Pesa SMS'),
        content: TextField(
            controller: ctrl,
            maxLines: 5,
            decoration: const InputDecoration(
                hintText: 'QJ12ABC345 Confirmed. Ksh250.00 paid to ...')),
        actions: [
          TextButton(
              onPressed: () => Navigator.pop(ctx), child: const Text('Cancel')),
          FilledButton(
              onPressed: () => Navigator.pop(ctx, ctrl.text),
              child: const Text('Parse')),
        ],
      ),
    );
    if (text == null || text.trim().isEmpty || !mounted) return;
    try {
      final p = await context.read<AppState>().parseSms(text);
      setState(() {
        _amount.text = p.amount.toString();
        _desc.text = p.description;
        _date = p.spentOn;
        _method = 'mpesa';
        _mpesaRef = p.mpesaRef;
        _mpesaNumber.text = '';
        _suggestion = p.categoryName;
        _categoryId = null;
      });
    } on ApiException catch (e) {
      if (mounted) snack(context, e.message, error: true);
    }
  }

  Future<void> _save() async {
    if (!_form.currentState!.validate()) return;

    if (_method == 'mpesa') {
      final number = _mpesaNumber.text.trim();
      final confirmed = await showDialog<bool>(
        context: context,
        builder: (ctx) => AlertDialog(
          title: const Text('Confirm M-Pesa number'),
          content: Text(
            'Use this M-Pesa number for the expense?\n\n$number',
            style: const TextStyle(fontSize: 17),
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(ctx, false),
              child: const Text('Edit'),
            ),
            FilledButton(
              onPressed: () => Navigator.pop(ctx, true),
              child: const Text('Confirm'),
            ),
          ],
        ),
      );
      if (!mounted || confirmed != true) return;
    }

    setState(() => _saving = true);
    final s = context.read<AppState>();
    try {
      final alerts = await s.addExpense(
        amount: double.parse(_amount.text),
        description: _desc.text.trim(),
        categoryId: _categoryId,
        paymentMethod: _method,
        mpesaRef: _mpesaRef,
        paymentDetails: _paymentDetails,
        date: _date,
      );
      if (!mounted) return;
      Navigator.pop(context);
      if (alerts.isNotEmpty) {
        // Budget threshold alert (80% warning / 100% exceeded)
        showDialog(
          context: Navigator.of(context, rootNavigator: true).context,
          builder: (ctx) => AlertDialog(
            icon: Icon(
                alerts.first.level == 'exceeded'
                    ? Icons.error
                    : Icons.warning_amber,
                color: statusColor(alerts.first.level),
                size: 36),
            title: Text(alerts.first.level == 'exceeded'
                ? 'Budget exceeded'
                : 'Budget warning'),
            content: Text(alerts.map((a) => a.message).join('\n\n')),
            actions: [
              TextButton(
                  onPressed: () => Navigator.pop(ctx), child: const Text('OK'))
            ],
          ),
        );
      }
    } on ApiException catch (e) {
      if (mounted) snack(context, e.message, error: true);
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  String? get _paymentDetails {
    switch (_method) {
      case 'mpesa':
        return 'M-Pesa number: ${_mpesaNumber.text.trim()}';
      case 'other':
        return _otherDetails.text.trim();
      default:
        return null;
    }
  }

  Future<void> _startCheckout() async {
    final amount = double.tryParse(_amount.text);
    if (amount == null || amount <= 0) {
      snack(context, 'Enter a valid amount before checkout.', error: true);
      return;
    }
    setState(() => _checkoutLoading = true);
    try {
      await context.read<AppState>().startCheckout(
            provider: _gateway,
            amount: amount,
            description: _desc.text.trim(),
          );
    } on ApiException catch (e) {
      if (mounted) snack(context, e.message, error: true);
    } finally {
      if (mounted) setState(() => _checkoutLoading = false);
    }
  }

  Future<void> _requestMpesaPayment() async {
    var waitingDialogOpen = false;
    final amount = double.tryParse(_amount.text);
    final number = _mpesaNumber.text.trim();
    if (amount == null || amount <= 0) {
      snack(context, 'Enter a valid amount before requesting payment.',
          error: true);
      return;
    }
    if (number.length < 9) {
      snack(context, 'Enter a valid M-Pesa number first.', error: true);
      return;
    }
    setState(() => _mpesaLoading = true);
    try {
      final checkoutRequestId =
          await context.read<AppState>().requestMpesaPayment(
            phoneNumber: number,
            amount: amount,
            description: _desc.text,
          );
      if (!mounted) return;
      waitingDialogOpen = true;
      unawaited(showDialog<void>(
        context: context,
        barrierDismissible: false,
        builder: (ctx) => AlertDialog(
          title: const Text('Waiting for M-Pesa'),
          content: const Row(
            children: [
              SizedBox(
                width: 22,
                height: 22,
                child: CircularProgressIndicator(strokeWidth: 2),
              ),
              SizedBox(width: 16),
              Expanded(child: Text('Complete or cancel the prompt on your phone.')),
            ],
          ),
        ),
      ));
      final result =
          await context.read<AppState>().waitForMpesaPayment(checkoutRequestId);
      if (!mounted) return;
      Navigator.of(context, rootNavigator: true).pop();
      waitingDialogOpen = false;
      await showDialog<void>(
        context: context,
        builder: (ctx) => AlertDialog(
          title: Text(switch (result.status) {
            'success' => 'Payment successful',
            'cancelled' => 'Payment cancelled',
            'insufficient_balance' => 'Insufficient balance',
            'pending' => 'Payment still processing',
            _ => 'Payment failed',
          }),
          content: Text(result.message),
          actions: [
            FilledButton(
              onPressed: () => Navigator.pop(ctx),
              child: const Text('OK'),
            ),
          ],
        ),
      );
    } on ApiException catch (e) {
      if (mounted) {
        if (waitingDialogOpen) {
          Navigator.of(context, rootNavigator: true).pop();
        }
        await showDialog<void>(
          context: context,
          builder: (ctx) => AlertDialog(
            title: const Text('Payment request failed'),
            content: Text(e.message),
            actions: [
              FilledButton(
                onPressed: () => Navigator.pop(ctx),
                child: const Text('OK'),
              ),
            ],
          ),
        );
      }
    } finally {
      if (mounted) setState(() => _mpesaLoading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final cats = context.watch<AppState>().categories;
    return Scaffold(
      appBar: AppBar(title: const Text('Add expense'), actions: [
        TextButton.icon(
            onPressed: _pasteSms,
            icon: const Icon(Icons.sms),
            label: const Text('M-Pesa SMS')),
      ]),
      body: Form(
        key: _form,
        child: ListView(padding: const EdgeInsets.all(16), children: [
          TextFormField(
            controller: _amount,
            autofocus: true,
            keyboardType: const TextInputType.numberWithOptions(decimal: true),
            decoration: const InputDecoration(
                labelText: 'Amount (KES)', prefixIcon: Icon(Icons.payments)),
            validator: (v) {
              final n = double.tryParse(v ?? '');
              return (n == null || n <= 0)
                  ? 'Enter an amount greater than 0'
                  : null;
            },
          ),
          const SizedBox(height: 12),
          TextFormField(
            controller: _desc,
            decoration: const InputDecoration(
                labelText: 'Description (e.g. Lunch at cafeteria)',
                prefixIcon: Icon(Icons.notes)),
            onChanged: _onDescChanged,
          ),
          const SizedBox(height: 12),
          DropdownButtonFormField<int?>(
            initialValue: _categoryId,
            decoration: InputDecoration(
              labelText: 'Category',
              prefixIcon: const Icon(Icons.category),
              helperText: _categoryId == null && _suggestion != null
                  ? 'Auto-detected: $_suggestion'
                  : 'Leave on Auto to categorize automatically',
            ),
            items: [
              const DropdownMenuItem<int?>(
                  value: null, child: Text('Auto-categorize')),
              for (final c in cats)
                DropdownMenuItem<int?>(value: c.id, child: Text(c.name)),
            ],
            onChanged: (v) => setState(() => _categoryId = v),
          ),
          const SizedBox(height: 12),
          DropdownButtonFormField<String>(
            initialValue: _method,
            decoration: const InputDecoration(
                labelText: 'Payment method',
                prefixIcon: Icon(Icons.account_balance_wallet)),
            items: const [
              DropdownMenuItem(value: 'cash', child: Text('Cash')),
              DropdownMenuItem(value: 'mpesa', child: Text('M-Pesa')),
              DropdownMenuItem(value: 'card', child: Text('Card / Bank')),
              DropdownMenuItem(value: 'other', child: Text('Other')),
            ],
            onChanged: (v) => setState(() => _method = v!),
          ),
          if (_method == 'mpesa') ...[
            const SizedBox(height: 12),
            TextFormField(
              controller: _mpesaNumber,
              keyboardType: TextInputType.phone,
              decoration: const InputDecoration(
                labelText: 'M-Pesa number',
                hintText: '07XX XXX XXX or 2547XX XXX XXX',
                prefixIcon: Icon(Icons.phone_android),
              ),
              validator: (v) => (v == null || v.trim().length < 9)
                  ? 'Enter the M-Pesa phone number'
                  : null,
            ),
            const SizedBox(height: 8),
            OutlinedButton.icon(
              onPressed: _mpesaLoading ? null : _requestMpesaPayment,
              icon: _mpesaLoading
                  ? const SizedBox(
                      width: 16,
                      height: 16,
                      child: CircularProgressIndicator(strokeWidth: 2),
                    )
                  : const Icon(Icons.phone_android),
              label: const Text('Send M-Pesa prompt'),
            ),
          ],
          if (_method == 'card') ...[
            const SizedBox(height: 12),
            DropdownButtonFormField<String>(
              initialValue: _gateway,
              decoration: const InputDecoration(
                labelText: 'Secure card gateway',
                prefixIcon: Icon(Icons.security),
              ),
              items: const [
                DropdownMenuItem(value: 'stripe', child: Text('Stripe')),
                DropdownMenuItem(
                    value: 'flutterwave', child: Text('Flutterwave')),
              ],
              onChanged: (v) => setState(() => _gateway = v!),
            ),
            const SizedBox(height: 8),
            const Text(
              'Card number and CVV are entered on the secure gateway page and never stored here.',
              style: TextStyle(fontSize: 12),
            ),
            const SizedBox(height: 8),
            OutlinedButton.icon(
              onPressed: _checkoutLoading ? null : _startCheckout,
              icon: _checkoutLoading
                  ? const SizedBox(
                      width: 16,
                      height: 16,
                      child: CircularProgressIndicator(strokeWidth: 2),
                    )
                  : const Icon(Icons.open_in_new),
              label: Text(
                  'Pay securely with ${_gateway == 'stripe' ? 'Stripe' : 'Flutterwave'}'),
            ),
          ],
          if (_method == 'other') ...[
            const SizedBox(height: 12),
            TextFormField(
              controller: _otherDetails,
              maxLength: 120,
              decoration: const InputDecoration(
                labelText: 'Payment details',
                hintText: 'For example: bank transfer or voucher',
                prefixIcon: Icon(Icons.more_horiz),
              ),
              validator: (v) => (v == null || v.trim().isEmpty)
                  ? 'Enter payment details'
                  : null,
            ),
          ],
          const SizedBox(height: 12),
          ListTile(
            shape: RoundedRectangleBorder(
                side: BorderSide(color: Theme.of(context).colorScheme.outline),
                borderRadius: BorderRadius.circular(4)),
            leading: const Icon(Icons.calendar_today),
            title: Text(DateFormat('EEE, d MMM yyyy').format(_date)),
            onTap: () async {
              final d = await showDatePicker(
                  context: context,
                  initialDate: _date,
                  firstDate: DateTime(2020),
                  lastDate: DateTime.now());
              if (d != null) setState(() => _date = d);
            },
          ),
          const SizedBox(height: 24),
          FilledButton.icon(
            onPressed: _saving ? null : _save,
            icon: _saving
                ? const SizedBox(
                    width: 18,
                    height: 18,
                    child: CircularProgressIndicator(strokeWidth: 2))
                : const Icon(Icons.check),
            label: const Text('Save expense'),
          ),
        ]),
      ),
    );
  }
}
