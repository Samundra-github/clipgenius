import 'package:flutter/material.dart';

import '../api.dart';
import '../config.dart';
import '../theme.dart';

class SettingsScreen extends StatefulWidget {
  const SettingsScreen({super.key});

  @override
  State<SettingsScreen> createState() => _SettingsScreenState();
}

class _SettingsScreenState extends State<SettingsScreen> {
  final ClipGeniusApi _api = ClipGeniusApi();
  late final TextEditingController _urlCtrl;
  String? _statusMsg;
  bool _connected = false;
  Map<String, dynamic>? _backendSettings;
  Map<String, dynamic>? _billingStatus;

  @override
  void initState() {
    super.initState();
    _urlCtrl = TextEditingController(text: AppConfig.serverUrl);
    _testAndLoad();
  }

  @override
  void dispose() {
    _urlCtrl.dispose();
    super.dispose();
  }

  Future<void> _testAndLoad() async {
    setState(() {
      _statusMsg = 'Checking backend...';
      _connected = false;
    });
    try {
      await _api.health();
      final s = await _api.getSettings();
      Map<String, dynamic>? b;
      if (AppConfig.isLoggedIn) {
        try {
          b = await _api.getBillingStatus();
        } catch (_) {}
      }
      if (!mounted) return;
      setState(() {
        _connected = true;
        _statusMsg = 'Connected to ClipGenius AI backend';
        _backendSettings = s;
        _billingStatus = b;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _connected = false;
        _statusMsg = 'Unreachable: $e';
        _backendSettings = null;
      });
    }
  }

  Future<void> _saveUrl() async {
    await AppConfig.setServerUrl(_urlCtrl.text);
    await _testAndLoad();
  }

  @override
  Widget build(BuildContext context) {
    final s = _backendSettings;
    final b = _billingStatus;
    return Scaffold(
      appBar: AppBar(title: const Text('Settings')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          if (b != null) ...[
            Card(
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Text(
                      'Export Credits & Plan',
                      style:
                          TextStyle(fontSize: 16, fontWeight: FontWeight.bold),
                    ),
                    const SizedBox(height: 8),
                    Text(
                      'Free Exports: ${b['free_exports_remaining'] ?? 0}/${b['free_exports_limit'] ?? 1}  •  Paid Credits: ${b['paid_credits'] ?? 0}  •  Daily Analysis: ${(b['paid_credits'] ?? 0) > 0 ? 'Unlimited' : '${b['daily_analysis_remaining'] ?? 0}/${b['daily_analysis_limit'] ?? 1}'}',
                      style: const TextStyle(
                        fontSize: 13,
                        color: AppTheme.primaryLight,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                    const SizedBox(height: 6),
                    const Text(
                      'Free: 1 analysis/day + 1 export  •  Basic: \$3 (10 exports)  •  Premium: \$7 (30 exports)',
                      style: TextStyle(fontSize: 12, color: Colors.white54),
                    ),
                  ],
                ),
              ),
            ),
            const SizedBox(height: 16),
          ],
          Card(
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Text(
                    'Backend Server URL',
                    style: TextStyle(fontSize: 16, fontWeight: FontWeight.bold),
                  ),
                  const SizedBox(height: 6),
                  const Text(
                    'Emulator: http://10.0.2.2:8010\nWi-Fi PC: http://<YOUR_PC_LAN_IP>:8010\nCloud: https://your-backend.onrender.com',
                    style: TextStyle(fontSize: 12, color: Colors.white54),
                  ),
                  const SizedBox(height: 12),
                  TextField(
                    controller: _urlCtrl,
                    decoration: const InputDecoration(
                      labelText: 'Server URL',
                    ),
                  ),
                  const SizedBox(height: 10),
                  if (_statusMsg != null)
                    Text(
                      _statusMsg!,
                      style: TextStyle(
                        fontSize: 12,
                        color: _connected ? AppTheme.emerald : AppTheme.amber,
                      ),
                    ),
                  const SizedBox(height: 12),
                  Row(
                    children: [
                      Expanded(
                        child: FilledButton.icon(
                          onPressed: _saveUrl,
                          icon: const Icon(Icons.check),
                          label: const Text('Save & Connect'),
                        ),
                      ),
                      const SizedBox(width: 10),
                      OutlinedButton(
                        onPressed: () async {
                          _urlCtrl.text = AppConfig.defaultServerUrl;
                          await _saveUrl();
                        },
                        child: const Text('Reset'),
                      ),
                    ],
                  ),
                ],
              ),
            ),
          ),
          if (s != null) ...[
            const SizedBox(height: 16),
            Card(
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Text(
                      'AI & Render Preferences',
                      style:
                          TextStyle(fontSize: 16, fontWeight: FontWeight.bold),
                    ),
                    const SizedBox(height: 12),
                    DropdownButtonFormField<String>(
                      value: (s['whisper_model'] ?? 'tiny').toString(),
                      decoration:
                          const InputDecoration(labelText: 'Whisper Model'),
                      items: const [
                        DropdownMenuItem(value: 'tiny', child: Text('tiny')),
                        DropdownMenuItem(value: 'base', child: Text('base')),
                        DropdownMenuItem(value: 'small', child: Text('small')),
                        DropdownMenuItem(
                            value: 'medium', child: Text('medium')),
                      ],
                      onChanged: (v) {
                        if (v != null) setState(() => s['whisper_model'] = v);
                      },
                    ),
                    const SizedBox(height: 12),
                    DropdownButtonFormField<String>(
                      value:
                          (s['default_export_preset'] ?? 'standard').toString(),
                      decoration: const InputDecoration(
                          labelText: 'Default Export Preset'),
                      items: const [
                        DropdownMenuItem(
                            value: 'standard', child: Text('Standard (30fps)')),
                        DropdownMenuItem(
                            value: 'high', child: Text('High (60fps)')),
                        DropdownMenuItem(
                            value: 'ultra', child: Text('Ultra (1440p)')),
                      ],
                      onChanged: (v) {
                        if (v != null) {
                          setState(() => s['default_export_preset'] = v);
                        }
                      },
                    ),
                    const SizedBox(height: 12),
                    SwitchListTile(
                      value: s['prefer_hw_accel'] == true,
                      title: const Text('Prefer Hardware Acceleration'),
                      onChanged: (v) =>
                          setState(() => s['prefer_hw_accel'] = v),
                    ),
                    const SizedBox(height: 8),
                    SizedBox(
                      width: double.infinity,
                      child: FilledButton(
                        onPressed: () async {
                          final messenger = ScaffoldMessenger.of(context);
                          final updated = await _api.updateSettings({
                            'whisper_model': s['whisper_model'],
                            'default_export_preset':
                                s['default_export_preset'],
                            'prefer_hw_accel': s['prefer_hw_accel'],
                          });
                          if (!mounted) return;
                          setState(() => _backendSettings = updated);
                          messenger.showSnackBar(
                            const SnackBar(
                                content: Text('Backend settings saved!')),
                          );
                        },
                        child: const Text('Save Backend Settings'),
                      ),
                    ),
                  ],
                ),
              ),
            ),
          ],
        ],
      ),
    );
  }
}
