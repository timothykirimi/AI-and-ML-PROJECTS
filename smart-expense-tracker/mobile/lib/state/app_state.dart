// Flutter's foundation library now exports annotations named Category and
// Summary; hide those names so the app models below remain unambiguous.
import 'package:firebase_auth/firebase_auth.dart' as firebase_auth;
import 'package:firebase_core/firebase_core.dart';
import 'package:flutter/foundation.dart' hide Category, Summary;
import 'package:google_sign_in/google_sign_in.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:intl/intl.dart';
import 'package:url_launcher/url_launcher.dart';

import '../api.dart';
import '../models.dart';
import '../pdf_export/pdf_export_stub.dart'
    if (dart.library.html) '../pdf_export/pdf_export_web.dart' as pdf_export;

class AppState extends ChangeNotifier {
  final ApiClient api = ApiClient();
  final _storage = const FlutterSecureStorage();

  User? user;
  bool booting = true;
  bool loading = false;
  String? error;

  String month = DateFormat('yyyy-MM').format(DateTime.now());
  List<Category> categories = [];
  List<Expense> expenses = [];
  Summary? summary;
  List<BudgetStatus> budgets = [];
  List<TrendPoint> trend = [];

  AppState() {
    api.onUnauthorized = () {
      logout();
    };
  }

  // ---------- auth ----------
  Future<void> init() async {
    try {
      final t = await _storage.read(key: 'token');
      if (t != null) {
        api.token = t;
        user = User.fromJson(await api.get('/auth/me'));
        await refresh();
      }
    } catch (_) {
      api.token = null;
    }
    booting = false;
    notifyListeners();
  }

  Future<String?> _authenticate(String path, Map<String, dynamic> body) async {
    loading = true;
    notifyListeners();
    try {
      final j = await api.post(path, body);
      api.token = j['access_token'];
      await _storage.write(key: 'token', value: api.token);
      user = User.fromJson(j['user']);
      await refresh();
      return null;
    } on ApiException catch (e) {
      return e.message;
    } finally {
      loading = false;
      notifyListeners();
    }
  }

  Future<String?> login(String email, String password) =>
      _authenticate('/auth/login', {'email': email, 'password': password});

  Future<String?> register(String name, String email, String password) =>
      _authenticate('/auth/register',
          {'full_name': name, 'email': email, 'password': password});

  Future<String?> socialSignIn(String provider) async {
    loading = true;
    notifyListeners();
    try {
      firebase_auth.UserCredential credential;
      if (provider == 'google' && !kIsWeb) {
        final googleUser = await GoogleSignIn.instance.authenticate();
        final googleAuth = googleUser.authentication;
        credential =
            await firebase_auth.FirebaseAuth.instance.signInWithCredential(
          firebase_auth.GoogleAuthProvider.credential(
              idToken: googleAuth.idToken),
        );
      } else {
        final authProvider = switch (provider) {
          'google' => firebase_auth.GoogleAuthProvider(),
          'microsoft' => firebase_auth.MicrosoftAuthProvider(),
          'apple' => firebase_auth.AppleAuthProvider(),
          _ => throw ApiException('Unsupported sign-in provider'),
        };
        credential = kIsWeb
            ? await firebase_auth.FirebaseAuth.instance
                .signInWithPopup(authProvider)
            : await firebase_auth.FirebaseAuth.instance
                .signInWithProvider(authProvider);
      }
      final idToken = await credential.user?.getIdToken();
      if (idToken == null) {
        throw ApiException('Firebase did not return an ID token.');
      }
      final j = await api.post('/auth/firebase', {'id_token': idToken});
      api.token = j['access_token'];
      await _storage.write(key: 'token', value: api.token);
      user = User.fromJson(j['user']);
      await refresh();
      return null;
    } on firebase_auth.FirebaseAuthException catch (e) {
      return e.message ?? 'Social sign-in failed.';
    } on FirebaseException catch (e) {
      return e.message ?? 'Firebase is not configured for this build.';
    } on ApiException catch (e) {
      return e.message;
    } finally {
      loading = false;
      notifyListeners();
    }
  }

  Future<void> logout() async {
    api.token = null;
    user = null;
    categories = [];
    expenses = [];
    summary = null;
    budgets = [];
    trend = [];
    await _storage.delete(key: 'token');
    notifyListeners();
  }

  // ---------- data ----------
  Future<void> setMonth(String m) async {
    month = m;
    await refresh();
  }

  void shiftMonth(int delta) {
    final d = DateTime.parse('$month-01');
    final n = DateTime(d.year, d.month + delta, 1);
    setMonth(DateFormat('yyyy-MM').format(n));
  }

  Future<void> refresh() async {
    loading = true;
    error = null;
    notifyListeners();
    try {
      final r = await Future.wait([
        api.get('/categories'),
        api.get('/expenses', {'month': month, 'limit': '500'}),
        api.get('/reports/summary', {'month': month}),
        api.get('/reports/trend', {'months': '6', 'end_month': month}),
      ]);
      categories = (r[0] as List).map((e) => Category.fromJson(e)).toList();
      expenses = (r[1] as List).map((e) => Expense.fromJson(e)).toList();
      summary = Summary.fromJson(r[2]);
      budgets = summary!.budgets;
      trend = (r[3] as List)
          .map((e) => TrendPoint(e['month'], (e['total'] as num).toDouble()))
          .toList();
    } on ApiException catch (e) {
      error = e.message;
    } finally {
      loading = false;
      notifyListeners();
    }
  }

  /// Returns alerts to show the user (80% / 100% budget thresholds).
  Future<List<AlertInfo>> addExpense({
    required double amount,
    required String description,
    int? categoryId,
    required String paymentMethod,
    String? mpesaRef,
    String? paymentDetails,
    required DateTime date,
  }) async {
    final j = await api.post('/expenses', {
      'amount': amount,
      'description': description,
      if (categoryId != null) 'category_id': categoryId,
      'payment_method': paymentMethod,
      if (mpesaRef != null) 'mpesa_ref': mpesaRef,
      if (paymentDetails != null && paymentDetails.trim().isNotEmpty)
        'payment_details': paymentDetails.trim(),
      'spent_on': DateFormat('yyyy-MM-dd').format(date),
    });
    await refresh();
    return (j['alerts'] as List).map((e) => AlertInfo.fromJson(e)).toList();
  }

  Future<void> deleteExpense(int id) async {
    await api.delete('/expenses/$id');
    await refresh();
  }

  Future<String?> suggestCategory(String description) async {
    if (description.trim().length < 3) return null;
    final j = await api
        .get('/expenses/suggest-category', {'description': description});
    return j['category_name'];
  }

  Future<ParsedSms> parseSms(String text) async =>
      ParsedSms.fromJson(await api.post('/expenses/parse-sms', {'text': text}));

  Future<void> addCategory(String name, String keywords) async {
    await api.post('/categories', {'name': name, 'keywords': keywords});
    await refresh();
  }

  Future<void> saveBudget(int? categoryId, double limit) async {
    await api.put('/budgets', {
      'month': month,
      if (categoryId != null) 'category_id': categoryId,
      'limit_amount': limit,
    });
    await refresh();
  }

  Future<void> deleteBudget(int id) async {
    await api.delete('/budgets/$id');
    await refresh();
  }

  Future<void> startCheckout({
    required String provider,
    required double amount,
    required String description,
  }) async {
    final result = await api.post('/payments/checkout', {
      'provider': provider,
      'amount': amount,
      'currency': 'KES',
      'description': description.isEmpty ? 'Expense payment' : description,
      'success_url': 'http://127.0.0.1:8000/payments/success',
      'cancel_url': 'http://127.0.0.1:8000/payments/cancel',
    });
    final url = Uri.parse(result['checkout_url'] as String);
    if (!await launchUrl(url, mode: LaunchMode.externalApplication)) {
      throw ApiException('Could not open the secure payment page.');
    }
  }

  Future<String> requestMpesaPayment({
    required String phoneNumber,
    required double amount,
    String description = 'Expense payment',
  }) async {
    final result = await api.post('/payments/mpesa/stk-push', {
      'phone_number': phoneNumber,
      'amount': amount,
      'description':
          description.trim().isEmpty ? 'Expense payment' : description.trim(),
    });
    final checkoutRequestId = result['checkout_request_id'] as String?;
    if (checkoutRequestId == null || checkoutRequestId.isEmpty) {
      throw ApiException('M-Pesa did not return a payment request ID.');
    }
    return checkoutRequestId;
  }

  Future<MpesaPaymentStatus> waitForMpesaPayment(
      String checkoutRequestId) async {
    for (var attempt = 0; attempt < 24; attempt++) {
      final result = MpesaPaymentStatus.fromJson(
        await api.get('/payments/mpesa/$checkoutRequestId')
            as Map<String, dynamic>,
      );
      if (result.status != 'pending') return result;
      await Future.delayed(const Duration(seconds: 5));
    }
    return MpesaPaymentStatus(
      'pending',
      'The payment is still processing. Check your M-Pesa messages and try again later.',
    );
  }

  Future<void> exportPdf() async {
    final bytes = await api.getBytes('/reports/export/pdf', {'month': month});
    await pdf_export.exportPdf(bytes, 'expenses_$month.pdf');
  }
}
