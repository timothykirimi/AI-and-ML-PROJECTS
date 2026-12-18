import 'package:flutter/foundation.dart';

/// Backend URL. Android emulator reaches your PC at 10.0.2.2.
/// Real phone: use your PC's LAN IP, e.g. http://192.168.1.10:8000
/// Override at run time:  flutter run --dart-define=API_URL=http://192.168.1.10:8000
const String apiBaseUrl = String.fromEnvironment('API_URL',
    defaultValue: kIsWeb ? 'http://127.0.0.1:8000' : 'http://10.0.2.2:8000');
