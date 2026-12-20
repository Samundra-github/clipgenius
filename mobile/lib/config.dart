import 'package:shared_preferences/shared_preferences.dart';

class AppConfig {
  static const String _kServerUrlKey = 'clipgenius_server_url';
  static const String _kAuthTokenKey = 'clipgenius_auth_token';
  static const String defaultServerUrl = String.fromEnvironment(
    'CLIPGENIUS_API_URL',
    defaultValue: 'http://10.0.2.2:8010',
  );

  static String _currentUrl = defaultServerUrl;
  static String _authToken = '';

  static String get serverUrl => _currentUrl;
  static String get authToken => _authToken;
  static bool get isLoggedIn => _authToken.isNotEmpty;

  static Future<void> load() async {
    final prefs = await SharedPreferences.getInstance();
    final saved = prefs.getString(_kServerUrlKey);
    if (saved != null && saved.trim().isNotEmpty) {
      _currentUrl = normalizeUrl(saved);
    }
    _authToken = (prefs.getString(_kAuthTokenKey) ?? '').trim();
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

  static Future<void> setAuthToken(String? token) async {
    final cleaned = (token ?? '').trim();
    _authToken = cleaned;
    final prefs = await SharedPreferences.getInstance();
    if (cleaned.isEmpty) {
      await prefs.remove(_kAuthTokenKey);
    } else {
      await prefs.setString(_kAuthTokenKey, cleaned);
    }
  }

  static String normalizeUrl(String raw) {
    var trimmed = raw.trim();
    while (trimmed.endsWith('/')) {
      trimmed = trimmed.substring(0, trimmed.length - 1);
    }
    if (trimmed.startsWith('http://') && trimmed.contains('.onrender.com')) {
      trimmed = 'https://${trimmed.substring('http://'.length)}';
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
