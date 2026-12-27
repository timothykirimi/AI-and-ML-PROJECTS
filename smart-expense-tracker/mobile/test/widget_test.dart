// This is a basic Flutter widget test.
//
// To perform an interaction with a widget in your test, use the WidgetTester
// utility in the flutter_test package. For example, you can send tap and scroll
// gestures. You can also use WidgetTester to find child widgets in the widget
// tree, read text, and verify that the values of widget properties are correct.

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:provider/provider.dart';

import 'package:smart_expense_tracker/main.dart';
import 'package:smart_expense_tracker/screens/auth_screen.dart';
import 'package:smart_expense_tracker/state/app_state.dart';

void main() {
  testWidgets('app shows its loading state', (WidgetTester tester) async {
    final state = AppState();
    await tester.pumpWidget(
      ChangeNotifierProvider.value(value: state, child: const App()),
    );

    expect(find.byType(CircularProgressIndicator), findsOneWidget);
  });

  testWidgets('auth screen omits unavailable social sign-in options',
      (WidgetTester tester) async {
    final state = AppState();
    await tester.pumpWidget(
      ChangeNotifierProvider.value(
        value: state,
        child: const MaterialApp(home: AuthScreen()),
      ),
    );

    expect(find.text('Log in'), findsOneWidget);
    expect(find.text('or continue with'), findsNothing);
    expect(find.text('Continue with Google'), findsNothing);
    expect(find.text('Continue with Microsoft'), findsNothing);
    expect(find.text('Continue with Apple'), findsNothing);
  });
}
