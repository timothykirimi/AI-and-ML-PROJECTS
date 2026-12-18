import 'package:intl/intl.dart';

String kes(num v) => 'KES ${NumberFormat('#,##0.##').format(v)}';

class User {
  final int id;
  final String fullName, email;
  User(this.id, this.fullName, this.email);
  factory User.fromJson(Map<String, dynamic> j) =>
      User(j['id'], j['full_name'], j['email']);
}

class Category {
  final int id;
  final String name, keywords;
  final bool isDefault;
  Category(this.id, this.name, this.keywords, this.isDefault);
  factory Category.fromJson(Map<String, dynamic> j) => Category(
      j['id'], j['name'], j['keywords'] ?? '', j['is_default'] ?? false);
}

class Expense {
  final int id;
  final double amount;
  final String description, paymentMethod;
  final int? categoryId;
  final String? categoryName, mpesaRef, paymentDetails;
  final DateTime spentOn;
  Expense(
      this.id,
      this.amount,
      this.description,
      this.categoryId,
      this.categoryName,
      this.paymentMethod,
      this.mpesaRef,
      this.paymentDetails,
      this.spentOn);
  factory Expense.fromJson(Map<String, dynamic> j) => Expense(
        j['id'],
        (j['amount'] as num).toDouble(),
        j['description'] ?? '',
        j['category_id'],
        j['category_name'],
        j['payment_method'],
        j['mpesa_ref'],
        j['payment_details'],
        DateTime.parse(j['spent_on']),
      );
}

class BudgetStatus {
  final int id;
  final int? categoryId;
  final String month, categoryName, status;
  final double limit, spent, percent;
  BudgetStatus(this.id, this.categoryId, this.month, this.categoryName,
      this.status, this.limit, this.spent, this.percent);
  factory BudgetStatus.fromJson(Map<String, dynamic> j) => BudgetStatus(
        j['id'],
        j['category_id'],
        j['month'],
        j['category_name'],
        j['status'],
        (j['limit_amount'] as num).toDouble(),
        (j['spent'] as num).toDouble(),
        (j['percent'] as num).toDouble(),
      );
}

class CategoryTotal {
  final String name;
  final double total, percent;
  CategoryTotal(this.name, this.total, this.percent);
  factory CategoryTotal.fromJson(Map<String, dynamic> j) => CategoryTotal(
      j['name'],
      (j['total'] as num).toDouble(),
      (j['percent'] as num).toDouble());
}

class Summary {
  final double total;
  final List<CategoryTotal> byCategory;
  final List<BudgetStatus> budgets;
  Summary(this.total, this.byCategory, this.budgets);
  factory Summary.fromJson(Map<String, dynamic> j) => Summary(
        (j['total'] as num).toDouble(),
        (j['by_category'] as List)
            .map((e) => CategoryTotal.fromJson(e))
            .toList(),
        (j['budgets'] as List).map((e) => BudgetStatus.fromJson(e)).toList(),
      );
}

class TrendPoint {
  final String month;
  final double total;
  TrendPoint(this.month, this.total);
}

class AlertInfo {
  final String level, message;
  AlertInfo(this.level, this.message);
  factory AlertInfo.fromJson(Map<String, dynamic> j) =>
      AlertInfo(j['level'], j['message']);
}

class ParsedSms {
  final double amount;
  final String description;
  final String? mpesaRef, categoryName;
  final int? categoryId;
  final DateTime spentOn;
  ParsedSms(this.amount, this.description, this.mpesaRef, this.spentOn,
      this.categoryId, this.categoryName);
  factory ParsedSms.fromJson(Map<String, dynamic> j) => ParsedSms(
        (j['amount'] as num).toDouble(),
        j['description'],
        j['mpesa_ref'],
        DateTime.parse(j['spent_on']),
        j['suggested_category_id'],
        j['suggested_category_name'],
      );
}

class MpesaPaymentStatus {
  final String status, message;
  MpesaPaymentStatus(this.status, this.message);
  factory MpesaPaymentStatus.fromJson(Map<String, dynamic> json) =>
      MpesaPaymentStatus(json['status'], json['message']);
}
