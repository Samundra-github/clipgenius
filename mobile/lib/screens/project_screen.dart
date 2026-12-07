import 'dart:async';

import 'package:flutter/material.dart';

import '../api.dart';
import '../config.dart';
import '../models.dart';
import '../theme.dart';
import 'editor_screen.dart';

const List<({String id, String label})> kLayoutOptions = [
  (id: 'facecam_top_gameplay_bottom', label: 'Facecam Top / Gameplay Bottom'),
  (id: 'gameplay_top_facecam_bottom', label: 'Gameplay Top / Facecam Bottom'),
  (id: 'facecam_left_gameplay_right', label: 'Facecam Left / Gameplay Right'),
  (id: 'gameplay_left_facecam_right', label: 'Gameplay Left / Facecam Right'),
  (id: 'fullscreen_gameplay', label: 'Full-Screen Gameplay'),
  (id: 'fullscreen_facecam', label: 'Full-Screen Facecam'),
  (id: 'facecam_overlay_gameplay', label: 'Facecam Overlay on Gameplay'),
  (id: 'custom', label: 'Custom Layout'),
];

class ProjectScreen extends StatefulWidget {
  final String projectId;
  const ProjectScreen({super.key, required this.projectId});

  @override
  State<ProjectScreen> createState() => _ProjectScreenState();
}

class _ProjectScreenState extends State<ProjectScreen> {
  final ClipGeniusApi _api = ClipGeniusApi();
  Project? _project;
  List<Highlight> _highlights = [];
  String _sort = 'score';
  bool _loading = true;
  BackgroundTask? _analysisTask;
  Timer? _pollTimer;

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void dispose() {
    _pollTimer?.cancel();
    super.dispose();
  }

  Future<void> _load() async {
    setState(() => _loading = true);
    try {
      final p = await _api.getProject(widget.projectId);
      final h = await _api.listHighlights(widget.projectId, sort: _sort);
      if (!mounted) return;
      setState(() {
        _project = p;
        _highlights = h;
        _loading = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() => _loading = false);
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Error loading project: $e')),
      );
    }
  }

  Future<void> _runAnalysis() async {
    try {
      final task = await _api.analyzeProject(widget.projectId);
      if (!mounted) return;
      setState(() => _analysisTask = task);
      _pollTimer?.cancel();
      _pollTimer = Timer.periodic(const Duration(seconds: 2), (_) async {
        try {
          final updated = await _api.getTask(task.id);
          if (!mounted) return;
          setState(() => _analysisTask = updated);
          if (updated.isTerminal) {
            _pollTimer?.cancel();
            await _load();
          }
        } catch (_) {
          _pollTimer?.cancel();
        }
      });
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Analysis failed: $e')),
      );
    }
  }

  Future<void> _openLayoutPickerAndEdit({Highlight? highlight}) async {
    String selectedLayout = 'facecam_top_gameplay_bottom';
    String selectedAspect = '9:16';

    final ok = await showModalBottomSheet<bool>(
      context: context,
      backgroundColor: AppTheme.panel,
      isScrollControlled: true,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setS) => Padding(
          padding: const EdgeInsets.fromLTRB(16, 16, 16, 24),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const Text(
                'Choose Clip Layout',
                style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold),
              ),
              const SizedBox(height: 12),
              Wrap(
                spacing: 8,
                runSpacing: 8,
                children: ['9:16', '16:9', '1:1']
                    .map(
                      (ar) => ChoiceChip(
                        label: Text(ar),
                        selected: selectedAspect == ar,
                        onSelected: (_) => setS(() => selectedAspect = ar),
                      ),
                    )
                    .toList(),
              ),
              const SizedBox(height: 12),
              SizedBox(
                height: 240,
                child: ListView(
                  children: kLayoutOptions
                      .map(
                        (opt) => RadioListTile<String>(
                          value: opt.id,
                          groupValue: selectedLayout,
                          title: Text(opt.label,
                              style: const TextStyle(fontSize: 14)),
                          onChanged: (v) {
                            if (v != null) setS(() => selectedLayout = v);
                          },
                        ),
                      )
                      .toList(),
                ),
              ),
              const SizedBox(height: 12),
              SizedBox(
                width: double.infinity,
                child: FilledButton(
                  onPressed: () => Navigator.pop(ctx, true),
                  child: const Text('Open Crop & Subtitle Editor'),
                ),
              ),
            ],
          ),
        ),
      ),
    );

    if (ok != true || !mounted) return;
    try {
      final clip = await _api.createClip(
        widget.projectId,
        highlightId: highlight?.id,
        name: highlight?.title ?? 'Manual Clip',
        startSec: highlight == null ? 0 : null,
        endSec: highlight == null ? 30 : null,
        layout: selectedLayout,
        aspectRatio: selectedAspect,
      );
      if (!mounted) return;
      Navigator.push(
        context,
        MaterialPageRoute(builder: (_) => EditorScreen(clipId: clip.id)),
      ).then((_) => _load());
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Could not create clip: $e')),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    final p = _project;
    return Scaffold(
      appBar: AppBar(
        title: Text(p?.name ?? 'Project'),
        actions: [
          PopupMenuButton<String>(
            initialValue: _sort,
            icon: const Icon(Icons.sort),
            onSelected: (v) {
              setState(() => _sort = v);
              _load();
            },
            itemBuilder: (_) => const [
              PopupMenuItem(value: 'score', child: Text('Highest AI Score')),
              PopupMenuItem(value: 'earliest', child: Text('Earliest')),
              PopupMenuItem(value: 'latest', child: Text('Latest')),
              PopupMenuItem(value: 'shortest', child: Text('Shortest')),
              PopupMenuItem(value: 'longest', child: Text('Longest')),
            ],
          ),
        ],
      ),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : RefreshIndicator(
              onRefresh: _load,
              child: ListView(
                padding: const EdgeInsets.all(16),
                children: [
                  if (p != null)
                    Card(
                      child: Padding(
                        padding: const EdgeInsets.all(14),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              '${p.width}x${p.height} • ${p.fps.toStringAsFixed(0)} fps • ${formatDuration(p.durationSec)}',
                              style: const TextStyle(
                                fontSize: 13,
                                color: Colors.white70,
                              ),
                            ),
                            const SizedBox(height: 12),
                            Row(
                              children: [
                                Expanded(
                                  child: FilledButton.icon(
                                    onPressed: (_analysisTask != null &&
                                            !_analysisTask!.isTerminal)
                                        ? null
                                        : _runAnalysis,
                                    icon: const Icon(Icons.auto_awesome),
                                    label: const Text('Run AI Detection'),
                                  ),
                                ),
                                const SizedBox(width: 10),
                                OutlinedButton.icon(
                                  onPressed: () => _openLayoutPickerAndEdit(),
                                  icon: const Icon(Icons.add),
                                  label: const Text('Manual'),
                                ),
                              ],
                            ),
                            if (_analysisTask != null &&
                                !_analysisTask!.isTerminal) ...[
                              const SizedBox(height: 12),
                              LinearProgressIndicator(
                                value: _analysisTask!.progress > 0
                                    ? _analysisTask!.progress / 100.0
                                    : null,
                              ),
                              const SizedBox(height: 6),
                              Row(
                                mainAxisAlignment:
                                    MainAxisAlignment.spaceBetween,
                                children: [
                                  Expanded(
                                    child: Text(
                                      _analysisTask!.message ?? 'Analyzing...',
                                      style: const TextStyle(
                                        fontSize: 12,
                                        color: Colors.white60,
                                      ),
                                    ),
                                  ),
                                  TextButton(
                                    onPressed: () =>
                                        _api.cancelTask(_analysisTask!.id),
                                    child: const Text('Cancel'),
                                  ),
                                ],
                              ),
                            ],
                          ],
                        ),
                      ),
                    ),
                  const SizedBox(height: 16),
                  Text(
                    'AI Viral Highlights (${_highlights.length})',
                    style: const TextStyle(
                      fontSize: 16,
                      fontWeight: FontWeight.bold,
                    ),
                  ),
                  const SizedBox(height: 10),
                  if (_highlights.isEmpty)
                    const Card(
                      child: Padding(
                        padding: EdgeInsets.all(20),
                        child: Text(
                          'Tap "Run AI Detection" to scan this video for viral moments, or tap "Manual" to create a custom clip.',
                          style: TextStyle(color: Colors.white60),
                        ),
                      ),
                    )
                  else
                    ..._highlights.map(_buildHighlightCard),
                ],
              ),
            ),
    );
  }

  Widget _buildHighlightCard(Highlight h) {
    final thumb = AppConfig.mediaUrl(h.thumbnailUrl);
    return Card(
      margin: const EdgeInsets.only(bottom: 12),
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                if (thumb.isNotEmpty)
                  Padding(
                    padding: const EdgeInsets.only(right: 12),
                    child: ClipRRect(
                      borderRadius: BorderRadius.circular(8),
                      child: Image.network(
                        thumb,
                        width: 72,
                        height: 46,
                        fit: BoxFit.cover,
                        errorBuilder: (_, __, ___) => const SizedBox.shrink(),
                      ),
                    ),
                  ),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        h.title,
                        style: const TextStyle(
                          fontWeight: FontWeight.w600,
                          fontSize: 15,
                        ),
                      ),
                      const SizedBox(height: 2),
                      Text(
                        '${formatDuration(h.startSec)} – ${formatDuration(h.endSec)} (${h.durationSec.toStringAsFixed(0)}s)',
                        style: const TextStyle(
                          fontSize: 12,
                          color: Colors.white54,
                        ),
                      ),
                    ],
                  ),
                ),
                Container(
                  padding:
                      const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                  decoration: BoxDecoration(
                    color: AppTheme.emerald.withValues(alpha: 0.18),
                    borderRadius: BorderRadius.circular(20),
                  ),
                  child: Text(
                    '${h.viralScore.round()}/100',
                    style: const TextStyle(
                      color: AppTheme.emerald,
                      fontWeight: FontWeight.bold,
                      fontSize: 12,
                    ),
                  ),
                ),
              ],
            ),
            if (h.reason.isNotEmpty) ...[
              const SizedBox(height: 8),
              Text(
                h.reason,
                style: const TextStyle(fontSize: 13, color: Colors.white70),
              ),
            ],
            if (h.transcriptPreview.isNotEmpty) ...[
              const SizedBox(height: 6),
              Text(
                '"${h.transcriptPreview}"',
                maxLines: 2,
                overflow: TextOverflow.ellipsis,
                style: const TextStyle(
                  fontSize: 12,
                  fontStyle: FontStyle.italic,
                  color: Colors.white54,
                ),
              ),
            ],
            const SizedBox(height: 10),
            SizedBox(
              width: double.infinity,
              child: FilledButton.icon(
                onPressed: () => _openLayoutPickerAndEdit(highlight: h),
                icon: const Icon(Icons.tune),
                label: const Text('Edit & Export Clip'),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
