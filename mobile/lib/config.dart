import 'package:shared_preferences/shared_preferences.dart';

class AppConfig {
  static const String _kServerUrlKey = 'clipgenius_server_url';
  static const String defaultServerUrl = String.fromEnvironment(
    'CLIPGENIUS_API_URL',
    defaultValue: 'http://10.0.2.2:8010',
  );

  static String _currentUrl = defaultServerUrl;

  static String get serverUrl => _currentUrl;

  static Future<void> load() async {
    final prefs = await SharedPreferences.getInstance();
    final saved = prefs.getString(_kServerUrlKey);
    if (saved != null && saved.trim().isNotEmpty) {
      _currentUrl = normalizeUrl(saved);
    }
  }

  static Future<void> setServerUrl(String url) async {
    final normalized = normalizeUrl(url);
    _currentUrl = normalized.isEmpty ? defaultServerUrl : normalized;
    final prefs = await SharedPreferences.getInstance();
    if (normalized.isEmpty) {
      await prefs.remove(_kServerUrlKey);
    } else {
      await prefs.setString(_kServerUrlKey, _currentUrl);
    }
  }

  static String normalizeUrl(String raw) {
    var trimmed = raw.trim();
    while (trimmed.endsWith('/')) {
      trimmed = trimmed.substring(0, trimmed.length - 1);
    }
    return trimmed;
  }

  static String mediaUrl(String? pathOrUrl) {
    if (pathOrUrl == null || pathOrUrl.isEmpty) return '';
    if (pathOrUrl.startsWith('http://') || pathOrUrl.startsWith('https://')) {
      return pathOrUrl;
    }
    final prefix = pathOrUrl.startsWith('/') ? '' : '/';
    return '$_currentUrl$prefix$pathOrUrl';
  }
}
