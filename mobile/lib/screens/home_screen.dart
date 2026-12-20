import 'dart:async';
import 'dart:io';

import 'package:flutter/material.dart';
import 'package:image_picker/image_picker.dart';

import '../api.dart';
import '../config.dart';
import '../models.dart';
import '../theme.dart';
import 'login_screen.dart';
import 'project_screen.dart';
import 'settings_screen.dart';

class HomeScreen extends StatefulWidget {
  const HomeScreen({super.key});

  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> {
  final ClipGeniusApi _api = ClipGeniusApi();
  List<Project> _projects = [];
  bool _loading = true;
  String? _error;

  @override
  void initState() {
    super.initState();
    _loadProjects();
  }

  Future<void> _loadProjects() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final list = await _api.listProjects();
      if (!mounted) return;
      setState(() {
        _projects = list;
        _loading = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _error = e.toString();
        _loading = false;
      });
    }
  }

  Future<void> _pickAndUploadVideo() async {
    final picker = ImagePicker();
    final xfile = await picker.pickVideo(source: ImageSource.gallery);
    if (xfile == null || !mounted) return;

    final nameCtrl = TextEditingController(
      text: xfile.name.replaceAll(RegExp(r'\.[^/.]+$'), ''),
    );
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        backgroundColor: AppTheme.panel,
        title: const Text('Upload Video'),
        content: TextField(
          controller: nameCtrl,
          decoration: const InputDecoration(labelText: 'Project Name'),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(ctx, false),
            child: const Text('Cancel'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(ctx, true),
            child: const Text('Upload'),
          ),
        ],
      ),
    );
    if (confirmed != true || !mounted) return;

    double progress = 0;
    StateSetter? setDialogState;
    showDialog(
      context: context,
      barrierDismissible: false,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setS) {
          setDialogState = setS;
          return AlertDialog(
            backgroundColor: AppTheme.panel,
            title: const Text('Uploading Video...'),
            content: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                LinearProgressIndicator(value: progress),
                const SizedBox(height: 12),
                Text('${(progress * 100).round()}%'),
              ],
            ),
          );
        },
      ),
    );

    try {
      final project = await _api.uploadFileChunked(
        file: File(xfile.path),
        projectName: nameCtrl.text,
        onProgress: (pct) {
          setDialogState?.call(() => progress = pct);
        },
      );
      if (!mounted) return;
      Navigator.pop(context); // close progress dialog
      await _loadProjects();
      if (!mounted) return;
      Navigator.push(
        context,
        MaterialPageRoute(builder: (_) => ProjectScreen(projectId: project.id)),
      ).then((_) => _loadProjects());
    } catch (e) {
      if (!mounted) return;
      Navigator.pop(context);
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Upload failed: $e')),
      );
    }
  }

  Future<void> _showImportUrlDialog() async {
    final urlCtrl = TextEditingController();
    final nameCtrl = TextEditingController();
    String quality = '720p';

    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setS) => AlertDialog(
          backgroundColor: AppTheme.panel,
          title: const Text('Import Video URL'),
          content: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                TextField(
                  controller: urlCtrl,
                  decoration: const InputDecoration(
                    labelText: 'YouTube / Video URL',
                    hintText: 'https://www.youtube.com/watch?v=...',
                  ),
                ),
                const SizedBox(height: 12),
                TextField(
                  controller: nameCtrl,
                  decoration: const InputDecoration(
                    labelText: 'Project Name (optional)',
                  ),
                ),
                const SizedBox(height: 12),
                DropdownButtonFormField<String>(
                  value: quality,
                  decoration: const InputDecoration(labelText: 'Import Quality'),
                  items: const [
                    DropdownMenuItem(value: '720p', child: Text('720p (Fastest)')),
                    DropdownMenuItem(value: '1080p', child: Text('1080p HD')),
                    DropdownMenuItem(value: 'best', child: Text('Best Available')),
                  ],
                  onChanged: (v) {
                    if (v != null) setS(() => quality = v);
                  },
                ),
              ],
            ),
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(ctx, false),
              child: const Text('Cancel'),
            ),
            FilledButton(
              onPressed: () => Navigator.pop(ctx, true),
              child: const Text('Import'),
            ),
          ],
        ),
      ),
    );
    if (ok != true || urlCtrl.text.trim().isEmpty || !mounted) return;

    try {
      final res = await _api.importUrl(
        url: urlCtrl.text.trim(),
        name: nameCtrl.text,
        quality: quality,
      );
      if (!mounted) return;
      await _pollTaskDialog(
        taskId: res.task.id,
        title: 'Importing Video...',
      );
      await _loadProjects();
      if (!mounted) return;
      Navigator.push(
        context,
        MaterialPageRoute(
          builder: (_) => ProjectScreen(projectId: res.project.id),
        ),
      ).then((_) => _loadProjects());
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Import failed: $e')),
      );
    }
  }

  Future<void> _pollTaskDialog({
    required String taskId,
    required String title,
  }) async {
    BackgroundTask? latest;
    bool cancelled = false;
    StateSetter? setS;

    showDialog(
      context: context,
      barrierDismissible: false,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setter) {
          setS = setter;
          final pct = latest?.progress ?? 0.0;
          return AlertDialog(
            backgroundColor: AppTheme.panel,
            title: Text(title),
            content: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                LinearProgressIndicator(value: pct > 0 ? pct / 100.0 : null),
                const SizedBox(height: 10),
                Text(
                  latest?.message ?? 'Starting...',
                  style: const TextStyle(fontSize: 13, color: Colors.white70),
                ),
              ],
            ),
            actions: [
              TextButton(
                onPressed: () async {
                  cancelled = true;
                  await _api.cancelTask(taskId);
                  if (ctx.mounted) Navigator.pop(ctx);
                },
                child: const Text('Cancel'),
              ),
            ],
          );
        },
      ),
    );

    while (!cancelled && mounted) {
      await Future.delayed(const Duration(seconds: 2));
      try {
        final t = await _api.getTask(taskId);
        latest = t;
        setS?.call(() {});
        if (t.isTerminal) {
          if (mounted) Navigator.pop(context);
          if (t.status == 'failed') {
            throw Exception(t.error ?? 'Task failed');
          }
          return;
        }
      } catch (e) {
        if (mounted) Navigator.pop(context);
        rethrow;
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: Row(
          children: [
            Container(
              padding: const EdgeInsets.all(6),
              decoration: BoxDecoration(
                color: AppTheme.primary.withValues(alpha: 0.2),
                borderRadius: BorderRadius.circular(10),
              ),
              child: const Icon(
                Icons.auto_awesome,
                color: AppTheme.primaryLight,
                size: 20,
              ),
            ),
            const SizedBox(width: 10),
            const Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  'ClipGenius AI',
                  style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold),
                ),
                Text(
                  'v2.0.0 Studio',
                  style: TextStyle(fontSize: 11, color: Colors.white54),
                ),
              ],
            ),
          ],
        ),
        actions: [
          IconButton(
            tooltip: AppConfig.isLoggedIn ? 'Account (Signed In)' : 'Sign In',
            onPressed: () async {
              if (AppConfig.isLoggedIn) {
                final signOut = await showDialog<bool>(
                  context: context,
                  builder: (ctx) => AlertDialog(
                    backgroundColor: AppTheme.panel,
                    title: const Text('Account'),
                    content: const Text('You are currently signed in.'),
                    actions: [
                      TextButton(
                        onPressed: () => Navigator.pop(ctx, false),
                        child: const Text('Close'),
                      ),
                      FilledButton(
                        onPressed: () => Navigator.pop(ctx, true),
                        child: const Text('Sign Out'),
                      ),
                    ],
                  ),
                );
                if (signOut == true) {
                  await AppConfig.setAuthToken(null);
                  if (mounted) {
                    setState(() {});
                    _loadProjects();
                  }
                }
              } else {
                final ok = await Navigator.push<bool>(
                  context,
                  MaterialPageRoute(builder: (_) => const LoginScreen()),
                );
                if (ok == true && mounted) {
                  setState(() {});
                  _loadProjects();
                }
              }
            },
            icon: Icon(
              AppConfig.isLoggedIn ? Icons.account_circle : Icons.login,
              color: AppConfig.isLoggedIn ? AppTheme.emerald : null,
            ),
          ),
          IconButton(
            tooltip: 'Refresh',
            onPressed: _loadProjects,
            icon: const Icon(Icons.refresh),
          ),
          IconButton(
            tooltip: 'Settings',
            onPressed: () {
              Navigator.push(
                context,
                MaterialPageRoute(builder: (_) => const SettingsScreen()),
              ).then((_) => _loadProjects());
            },
            icon: const Icon(Icons.settings_outlined),
          ),
        ],
      ),
      body: RefreshIndicator(
        onRefresh: _loadProjects,
        child: ListView(
          padding: const EdgeInsets.all(16),
          children: [
            Row(
              children: [
                Expanded(
                  child: FilledButton.icon(
                    onPressed: _pickAndUploadVideo,
                    icon: const Icon(Icons.upload_file),
                    label: const Text('Upload Video'),
                    style: FilledButton.styleFrom(
                      padding: const EdgeInsets.symmetric(vertical: 14),
                    ),
                  ),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: OutlinedButton.icon(
                    onPressed: _showImportUrlDialog,
                    icon: const Icon(Icons.link),
                    label: const Text('Import URL'),
                    style: OutlinedButton.styleFrom(
                      padding: const EdgeInsets.symmetric(vertical: 14),
                      side: const BorderSide(color: AppTheme.border),
                    ),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 16),
            if (_error != null)
              Card(
                child: Padding(
                  padding: const EdgeInsets.all(16),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      const Text(
                        'Cannot reach ClipGenius backend',
                        style: TextStyle(
                          fontWeight: FontWeight.bold,
                          color: AppTheme.amber,
                        ),
                      ),
                      const SizedBox(height: 6),
                      Text(
                        'Server: ${AppConfig.serverUrl}\n$_error',
                        style: const TextStyle(
                          fontSize: 12,
                          color: Colors.white60,
                        ),
                      ),
                      const SizedBox(height: 10),
                      OutlinedButton.icon(
                        onPressed: () {
                          Navigator.push(
                            context,
                            MaterialPageRoute(
                              builder: (_) => const SettingsScreen(),
                            ),
                          ).then((_) => _loadProjects());
                        },
                        icon: const Icon(Icons.settings),
                        label: const Text('Configure Server URL'),
                      ),
                    ],
                  ),
                ),
              )
            else if (_loading)
              const Padding(
                padding: EdgeInsets.symmetric(vertical: 48),
                child: Center(child: CircularProgressIndicator()),
              )
            else if (_projects.isEmpty)
              const Card(
                child: Padding(
                  padding: EdgeInsets.all(24),
                  child: Column(
                    children: [
                      Icon(Icons.video_library_outlined,
                          size: 40, color: Colors.white38),
                      SizedBox(height: 12),
                      Text(
                        'No projects yet',
                        style: TextStyle(
                          fontSize: 16,
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                      SizedBox(height: 6),
                      Text(
                        'Upload a recording or import a YouTube/stream URL to detect viral moments.',
                        textAlign: TextAlign.center,
                        style: TextStyle(fontSize: 13, color: Colors.white54),
                      ),
                    ],
                  ),
                ),
              )
            else
              ..._projects.map(_buildProjectCard),
          ],
        ),
      ),
    );
  }

  Widget _buildProjectCard(Project p) {
    final thumb = AppConfig.mediaUrl(p.thumbnailUrl);
    return Card(
      margin: const EdgeInsets.only(bottom: 12),
      child: InkWell(
        borderRadius: BorderRadius.circular(16),
        onTap: () {
          Navigator.push(
            context,
            MaterialPageRoute(builder: (_) => ProjectScreen(projectId: p.id)),
          ).then((_) => _loadProjects());
        },
        child: Padding(
          padding: const EdgeInsets.all(12),
          child: Row(
            children: [
              ClipRRect(
                borderRadius: BorderRadius.circular(10),
                child: Container(
                  width: 96,
                  height: 60,
                  color: AppTheme.panelAlt,
                  child: thumb.isNotEmpty
                      ? Image.network(
                          thumb,
                          fit: BoxFit.cover,
                          errorBuilder: (_, __, ___) =>
                              const Icon(Icons.movie, color: Colors.white38),
                        )
                      : const Icon(Icons.movie, color: Colors.white38),
                ),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      p.name,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(
                        fontWeight: FontWeight.w600,
                        fontSize: 15,
                      ),
                    ),
                    const SizedBox(height: 4),
                    Text(
                      '${formatDuration(p.durationSec)} • ${p.width}x${p.height} • ${formatBytes(p.fileSizeBytes)}',
                      style: const TextStyle(fontSize: 12, color: Colors.white54),
                    ),
                    const SizedBox(height: 4),
                    Text(
                      '${p.highlightsCount} highlights • ${p.clipsCount} clips',
                      style: const TextStyle(
                        fontSize: 12,
                        color: AppTheme.primaryLight,
                      ),
                    ),
                  ],
                ),
              ),
              IconButton(
                icon: const Icon(Icons.delete_outline, color: Colors.white38),
                onPressed: () async {
                  await _api.deleteProject(p.id);
                  _loadProjects();
                },
              ),
            ],
          ),
        ),
      ),
    );
  }
}
