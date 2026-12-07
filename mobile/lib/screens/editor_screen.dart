import 'dart:async';

import 'package:flutter/material.dart';

import '../api.dart';
import '../config.dart';
import '../models.dart';
import '../theme.dart';
import 'player_screen.dart';
import 'project_screen.dart';

const List<({String id, String label})> kSubtitlePresets = [
  (id: 'bold_pop', label: 'Bold Pop'),
  (id: 'gaming_neon', label: 'Gaming Neon'),
  (id: 'clean_minimal', label: 'Clean Minimal'),
  (id: 'yellow_highlight', label: 'Yellow Highlight'),
  (id: 'boxed_caption', label: 'Boxed Caption'),
  (id: 'kinetic_gradient', label: 'Kinetic Gradient'),
];

class EditorScreen extends StatefulWidget {
  final String clipId;
  const EditorScreen({super.key, required this.clipId});

  @override
  State<EditorScreen> createState() => _EditorScreenState();
}

class _EditorScreenState extends State<EditorScreen>
    with SingleTickerProviderStateMixin {
  final ClipGeniusApi _api = ClipGeniusApi();
  late final TabController _tabs;
  ClipProject? _clip;
  List<ExportRecord> _exports = [];
  String? _previewUrl;
  bool _loading = true;
  bool _busy = false;
  String _exportPreset = 'standard';
  BackgroundTask? _activeTask;
  Timer? _taskTimer;

  final List<TextEditingController> _subCtrls = [];

  @override
  void initState() {
    super.initState();
    _tabs = TabController(length: 4, vsync: this);
    _load();
  }

  @override
  void dispose() {
    _taskTimer?.cancel();
    _tabs.dispose();
    for (final c in _subCtrls) {
      c.dispose();
    }
    super.dispose();
  }

  void _syncSubControllers(ClipProject c) {
    for (final ctrl in _subCtrls) {
      ctrl.dispose();
    }
    _subCtrls.clear();
    for (final cue in c.subtitles) {
      _subCtrls.add(TextEditingController(text: cue.text));
    }
  }

  Future<void> _load() async {
    setState(() => _loading = true);
    try {
      final c = await _api.getClip(widget.clipId);
      final ex = await _api.listExports(widget.clipId);
      final prev = await _api.previewFrame(widget.clipId);
      if (!mounted) return;
      _syncSubControllers(c);
      setState(() {
        _clip = c;
        _exports = ex;
        _previewUrl = prev;
        _loading = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() => _loading = false);
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Failed to load clip: $e')),
      );
    }
  }

  Future<void> _refreshPreview() async {
    final c = _clip;
    if (c == null) return;
    try {
      final url = await _api.previewFrame(
        c.id,
        layout: c.layout,
        splitRatio: c.splitRatio,
        facecamCrop: c.facecamCrop,
        gameplayCrop: c.gameplayCrop,
      );
      if (!mounted) return;
      setState(() => _previewUrl = '$url&t=${DateTime.now().millisecondsSinceEpoch}');
    } catch (_) {}
  }

  Future<void> _patchClip(Map<String, dynamic> patch) async {
    final c = _clip;
    if (c == null) return;
    setState(() => _busy = true);
    try {
      final updated = await _api.updateClip(c.id, patch);
      if (!mounted) return;
      setState(() {
        _clip = updated;
        _busy = false;
      });
      await _refreshPreview();
    } catch (e) {
      if (!mounted) return;
      setState(() => _busy = false);
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Update failed: $e')),
      );
    }
  }

  Future<void> _detectRegions() async {
    final c = _clip;
    if (c == null) return;
    setState(() => _busy = true);
    try {
      final updated = await _api.detectRegions(c.id);
      if (!mounted) return;
      setState(() {
        _clip = updated;
        _busy = false;
      });
      await _refreshPreview();
    } catch (e) {
      if (!mounted) return;
      setState(() => _busy = false);
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('AI detect failed: $e')),
      );
    }
  }

  void _pollTask(BackgroundTask task, {VoidCallback? onDone}) {
    setState(() => _activeTask = task);
    _taskTimer?.cancel();
    _taskTimer = Timer.periodic(const Duration(seconds: 2), (_) async {
      try {
        final t = await _api.getTask(task.id);
        if (!mounted) return;
        setState(() => _activeTask = t);
        if (t.isTerminal) {
          _taskTimer?.cancel();
          onDone?.call();
        }
      } catch (_) {
        _taskTimer?.cancel();
      }
    });
  }

  Future<void> _generateSubtitles() async {
    final c = _clip;
    if (c == null) return;
    setState(() => _busy = true);
    try {
      final updated = await _api.generateSubtitles(
        c.id,
        preset: c.subtitlePreset,
      );
      if (!mounted) return;
      _syncSubControllers(updated);
      setState(() {
        _clip = updated;
        _busy = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() => _busy = false);
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Subtitle generation failed: $e')),
      );
    }
  }

  Future<void> _saveSubtitles() async {
    final c = _clip;
    if (c == null) return;
    setState(() => _busy = true);
    try {
      for (int i = 0; i < c.subtitles.length && i < _subCtrls.length; i++) {
        c.subtitles[i].text = _subCtrls[i].text;
      }
      final updated = await _api.saveSubtitles(c.id, c.subtitles);
      if (!mounted) return;
      _syncSubControllers(updated);
      setState(() {
        _clip = updated;
        _busy = false;
      });
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Subtitles saved & word timings synced!')),
      );
    } catch (e) {
      if (!mounted) return;
      setState(() => _busy = false);
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Save subtitles failed: $e')),
      );
    }
  }

  Future<void> _exportClip() async {
    final c = _clip;
    if (c == null) return;
    try {
      final res = await _api.exportClip(c.id, preset: _exportPreset);
      if (!mounted) return;
      _pollTask(res.task, onDone: () async {
        final ex = await _api.listExports(c.id);
        if (mounted) setState(() => _exports = ex);
      });
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Export failed: $e')),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    final c = _clip;
    return Scaffold(
      appBar: AppBar(
        title: Text(c?.name ?? 'Clip Editor'),
        actions: [
          if (_busy)
            const Padding(
              padding: EdgeInsets.all(14),
              child: SizedBox(
                width: 18,
                height: 18,
                child: CircularProgressIndicator(strokeWidth: 2),
              ),
            ),
          IconButton(
            tooltip: 'Refresh Preview',
            onPressed: _refreshPreview,
            icon: const Icon(Icons.refresh),
          ),
        ],
        bottom: TabBar(
          controller: _tabs,
          tabs: const [
            Tab(text: 'Layout'),
            Tab(text: 'Subtitles'),
            Tab(text: 'Audio'),
            Tab(text: 'Export'),
          ],
        ),
      ),
      body: _loading || c == null
          ? const Center(child: CircularProgressIndicator())
          : Column(
              children: [
                Container(
                  height: 210,
                  width: double.infinity,
                  color: Colors.black,
                  child: _previewUrl != null && _previewUrl!.isNotEmpty
                      ? Image.network(
                          AppConfig.mediaUrl(_previewUrl),
                          fit: BoxFit.contain,
                          errorBuilder: (_, __, ___) => const Center(
                            child: Text('Preview unavailable'),
                          ),
                        )
                      : const Center(child: CircularProgressIndicator()),
                ),
                Expanded(
                  child: TabBarView(
                    controller: _tabs,
                    children: [
                      _buildLayoutTab(c),
                      _buildSubtitlesTab(c),
                      _buildAudioTab(c),
                      _buildExportTab(c),
                    ],
                  ),
                ),
              ],
            ),
    );
  }

  Widget _buildLayoutTab(ClipProject c) {
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        DropdownButtonFormField<String>(
          value: kLayoutOptions.any((e) => e.id == c.layout)
              ? c.layout
              : kLayoutOptions.first.id,
          decoration: const InputDecoration(labelText: 'Composition Layout'),
          items: kLayoutOptions
              .map((o) => DropdownMenuItem(value: o.id, child: Text(o.label)))
              .toList(),
          onChanged: (v) {
            if (v != null) _patchClip({'layout': v});
          },
        ),
        const SizedBox(height: 14),
        Text('Split Ratio: ${(c.splitRatio * 100).round()}%'),
        Slider(
          value: c.splitRatio.clamp(0.2, 0.8),
          min: 0.2,
          max: 0.8,
          onChanged: (v) {
            setState(() {
              _clip = ClipProject(
                id: c.id,
                projectId: c.projectId,
                name: c.name,
                startSec: c.startSec,
                endSec: c.endSec,
                layout: c.layout,
                aspectRatio: c.aspectRatio,
                splitPreset: 'custom',
                splitRatio: v,
                facecamCrop: c.facecamCrop,
                gameplayCrop: c.gameplayCrop,
                subtitlesEnabled: c.subtitlesEnabled,
                subtitlePreset: c.subtitlePreset,
                subtitles: c.subtitles,
                gameAudioVolume: c.gameAudioVolume,
                voiceAudioVolume: c.voiceAudioVolume,
                musicVolume: c.musicVolume,
                normalizeAudio: c.normalizeAudio,
                dynamicTrackingEnabled: c.dynamicTrackingEnabled,
              );
            });
          },
          onChangeEnd: (v) =>
              _patchClip({'split_ratio': v, 'split_preset': 'custom'}),
        ),
        const SizedBox(height: 10),
        Row(
          children: [
            Expanded(
              child: FilledButton.icon(
                onPressed: _detectRegions,
                icon: const Icon(Icons.face_retouching_natural),
                label: const Text('AI Detect Crops'),
              ),
            ),
            const SizedBox(width: 10),
            Expanded(
              child: OutlinedButton.icon(
                onPressed: () async {
                  final task = await _api.startTracking(c.id);
                  if (!mounted) return;
                  _pollTask(task, onDone: () async {
                    await _api.acceptTrackingSuggestions(c.id);
                    await _load();
                  });
                },
                icon: const Icon(Icons.track_changes),
                label: const Text('Auto Track'),
              ),
            ),
          ],
        ),
        if (_activeTask != null && !_activeTask!.isTerminal) ...[
          const SizedBox(height: 12),
          LinearProgressIndicator(
            value: _activeTask!.progress > 0
                ? _activeTask!.progress / 100.0
                : null,
          ),
          const SizedBox(height: 4),
          Text(
            _activeTask!.message ?? 'Processing...',
            style: const TextStyle(fontSize: 12, color: Colors.white60),
          ),
        ],
      ],
    );
  }

  Widget _buildSubtitlesTab(ClipProject c) {
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        SwitchListTile(
          value: c.subtitlesEnabled,
          title: const Text('Burn Subtitles into Export'),
          onChanged: (v) => _patchClip({'subtitles_enabled': v}),
        ),
        const SizedBox(height: 8),
        DropdownButtonFormField<String>(
          value: kSubtitlePresets.any((e) => e.id == c.subtitlePreset)
              ? c.subtitlePreset
              : 'bold_pop',
          decoration: const InputDecoration(labelText: 'Caption Style Preset'),
          items: kSubtitlePresets
              .map((p) => DropdownMenuItem(value: p.id, child: Text(p.label)))
              .toList(),
          onChanged: (v) {
            if (v != null) _patchClip({'subtitle_preset': v});
          },
        ),
        const SizedBox(height: 12),
        Row(
          children: [
            Expanded(
              child: OutlinedButton.icon(
                onPressed: _generateSubtitles,
                icon: const Icon(Icons.subtitles),
                label: const Text('Generate AI'),
              ),
            ),
            const SizedBox(width: 10),
            Expanded(
              child: FilledButton.icon(
                onPressed: c.subtitles.isEmpty ? null : _saveSubtitles,
                icon: const Icon(Icons.save),
                label: const Text('Save Edits'),
              ),
            ),
          ],
        ),
        const SizedBox(height: 14),
        if (c.subtitles.isEmpty)
          const Text(
            'No subtitles yet. Tap "Generate AI" to transcribe speech.',
            style: TextStyle(color: Colors.white54),
          )
        else
          ...List.generate(c.subtitles.length, (i) {
            final cue = c.subtitles[i];
            return Padding(
              padding: const EdgeInsets.only(bottom: 10),
              child: TextField(
                controller: _subCtrls[i],
                decoration: InputDecoration(
                  labelText:
                      '${cue.start.toStringAsFixed(1)}s – ${cue.end.toStringAsFixed(1)}s',
                ),
              ),
            );
          }),
      ],
    );
  }

  Widget _buildAudioTab(ClipProject c) {
    double gameVol = c.gameAudioVolume;
    double voiceVol = c.voiceAudioVolume;
    double musicVol = c.musicVolume;
    bool norm = c.normalizeAudio;

    return StatefulBuilder(
      builder: (ctx, setS) => ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Text('Game / Source Audio: ${(gameVol * 100).round()}%'),
          Slider(
            value: gameVol.clamp(0.0, 2.0),
            max: 2.0,
            onChanged: (v) => setS(() => gameVol = v),
          ),
          Text('Voice Boost: ${(voiceVol * 100).round()}%'),
          Slider(
            value: voiceVol.clamp(0.0, 2.0),
            max: 2.0,
            onChanged: (v) => setS(() => voiceVol = v),
          ),
          Text('Background Music: ${(musicVol * 100).round()}%'),
          Slider(
            value: musicVol.clamp(0.0, 1.0),
            max: 1.0,
            onChanged: (v) => setS(() => musicVol = v),
          ),
          SwitchListTile(
            value: norm,
            title: const Text('Loudness Normalization (-14 LUFS)'),
            onChanged: (v) => setS(() => norm = v),
          ),
          const SizedBox(height: 12),
          FilledButton.icon(
            onPressed: () => _patchClip({
              'game_audio_volume': gameVol,
              'voice_audio_volume': voiceVol,
              'music_volume': musicVol,
              'normalize_audio': norm,
            }),
            icon: const Icon(Icons.save),
            label: const Text('Save Audio Mix'),
          ),
        ],
      ),
    );
  }

  Widget _buildExportTab(ClipProject c) {
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        DropdownButtonFormField<String>(
          value: _exportPreset,
          decoration: const InputDecoration(labelText: 'Export Quality'),
          items: const [
            DropdownMenuItem(
                value: 'standard', child: Text('Standard (1080x1920, 30fps)')),
            DropdownMenuItem(
                value: 'high', child: Text('High Quality (1080x1920, 60fps)')),
            DropdownMenuItem(
                value: 'ultra', child: Text('Ultra Quality (1440x2560)')),
          ],
          onChanged: (v) {
            if (v != null) setState(() => _exportPreset = v);
          },
        ),
        const SizedBox(height: 12),
        FilledButton.icon(
          onPressed: (_activeTask != null && !_activeTask!.isTerminal)
              ? null
              : _exportClip,
          icon: const Icon(Icons.movie_creation_outlined),
          label: const Text('Render Final MP4'),
        ),
        if (_activeTask != null && !_activeTask!.isTerminal) ...[
          const SizedBox(height: 12),
          LinearProgressIndicator(
            value: _activeTask!.progress > 0
                ? _activeTask!.progress / 100.0
                : null,
          ),
          const SizedBox(height: 6),
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              Expanded(
                child: Text(
                  _activeTask!.message ?? 'Rendering...',
                  style: const TextStyle(fontSize: 12, color: Colors.white60),
                ),
              ),
              TextButton(
                onPressed: () => _api.cancelTask(_activeTask!.id),
                child: const Text('Cancel'),
              ),
            ],
          ),
        ],
        const SizedBox(height: 18),
        Text(
          'Rendered Exports (${_exports.length})',
          style: const TextStyle(fontWeight: FontWeight.bold),
        ),
        const SizedBox(height: 8),
        ..._exports.map(
          (ex) => Card(
            margin: const EdgeInsets.only(bottom: 8),
            child: ListTile(
              leading: const Icon(Icons.video_file, color: AppTheme.primaryLight),
              title: Text('${ex.preset.toUpperCase()} • ${ex.width}x${ex.height}'),
              subtitle: Text('${ex.status} • ${formatBytes(ex.fileSizeBytes)}'),
              trailing: ex.status == 'completed'
                  ? FilledButton(
                      onPressed: () {
                        Navigator.push(
                          context,
                          MaterialPageRoute(
                            builder: (_) => PlayerScreen(
                              exportRecord: ex,
                              clipName: c.name,
                            ),
                          ),
                        );
                      },
                      child: const Text('Watch / Save'),
                    )
                  : null,
            ),
          ),
        ),
      ],
    );
  }
}
