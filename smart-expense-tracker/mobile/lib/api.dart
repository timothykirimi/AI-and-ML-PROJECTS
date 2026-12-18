import 'dart:convert';
import 'dart:typed_data';

import 'package:http/http.dart' as http;

import 'config.dart';

class ApiException implements Exception {
  final String message;
  final int? status;
  ApiException(this.message, [this.status]);
  @override
  String toString() => message;
}

class ApiClient {
  String? token;
  void Function()? onUnauthorized;

  Uri _uri(String path, [Map<String, String>? query]) =>
      Uri.parse('$apiBaseUrl$path').replace(queryParameters: query);

  Map<String, String> get _headers => {
        'Content-Type': 'application/json',
        if (token != null) 'Authorization': 'Bearer $token',
      };

  http.Response _check(http.Response r) {
    if (r.statusCode >= 200 && r.statusCode < 300) return r;
    var msg = 'Request failed (${r.statusCode})';
    try {
      final detail = jsonDecode(utf8.decode(r.bodyBytes))['detail'];
      if (detail is String) {
        msg = detail;
      } else if (detail is List && detail.isNotEmpty) {
        msg = detail.map((e) => e['msg']).join(', ');
      }
    } catch (_) {}
    if (r.statusCode == 401 && token != null) onUnauthorized?.call();
    throw ApiException(msg, r.statusCode);
  }

  Future<http.Response> _run(Future<http.Response> f) async {
    try {
      return _check(await f.timeout(const Duration(seconds: 20)));
    } on ApiException {
      rethrow;
    } catch (_) {
      throw ApiException('Cannot reach the server. Check your internet connection.');
    }
  }

  dynamic _json(http.Response r) => r.body.isEmpty ? null : jsonDecode(utf8.decode(r.bodyBytes));

  Future<dynamic> get(String path, [Map<String, String>? q]) async =>
      _json(await _run(http.get(_uri(path, q), headers: _headers)));

  Future<dynamic> post(String path, Map<String, dynamic> body) async =>
      _json(await _run(http.post(_uri(path), headers: _headers, body: jsonEncode(body))));

  Future<dynamic> put(String path, Map<String, dynamic> body) async =>
      _json(await _run(http.put(_uri(path), headers: _headers, body: jsonEncode(body))));

  Future<void> delete(String path) async => _run(http.delete(_uri(path), headers: _headers));

  Future<Uint8List> getBytes(String path, [Map<String, String>? q]) async =>
      (await _run(http.get(_uri(path, q), headers: _headers))).bodyBytes;
}
