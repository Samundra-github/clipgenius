import 'dart:io';

import 'package:flutter/material.dart';
import 'package:gal/gal.dart';
import 'package:path_provider/path_provider.dart';
import 'package:share_plus/share_plus.dart';
import 'package:video_player/video_player.dart';

import '../api.dart';
import '../config.dart';
import '../models.dart';
import '../theme.dart';

class PlayerScreen extends StatefulWidget {
  final ExportRecord exportRecord;
  final String clipName;

  const PlayerScreen({
    super.key,
    required this.exportRecord,
    required this.clipName,
  });

  @override
  State<PlayerScreen> createState() => _PlayerScreenState();
}

class _PlayerScreenState extends State<PlayerScreen> {
  final ClipGeniusApi _api = ClipGeniusApi();
  late final VideoPlayerController _controller;
  bool _initialized = false;
  bool _downloading = false;
  double _downloadPct = 0.0;
  String? _localPath;

  @override
  void initState() {
    super.initState();
    final stream = widget.exportRecord.streamUrl ??
        widget.exportRecord.downloadUrl ??
        '/api/exports/${widget.exportRecord.id}/stream';
    _controller = VideoPlayerController.networkUrl(
      Uri.parse(AppConfig.mediaUrl(stream)),
    )..initialize().then((_) {
        if (!mounted) return;
        setState(() => _initialized = true);
        _controller.setLooping(true);
        _controller.play();
      });
  }

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  Future<String> _ensureDownloaded() async {
    if (_localPath != null && await File(_localPath!).exists()) {
      return _localPath!;
    }
    setState(() {
      _downloading = true;
      _downloadPct = 0.0;
    });
    final dir = await getTemporaryDirectory();
    final safeName = widget.clipName
        .replaceAll(RegExp(r'[^a-zA-Z0-9_-]+'), '_')
        .replaceAll(RegExp(r'^_+|_+$'), '');
    final filePath =
        '${dir.path}/${safeName.isEmpty ? "clipgenius" : safeName}_${widget.exportRecord.id}.mp4';
    final url = widget.exportRecord.downloadUrl ??
        '/api/exports/${widget.exportRecord.id}/download';
    await _api.downloadToFile(url, filePath, (pct) {
      if (mounted) setState(() => _downloadPct = pct);
    });
    if (mounted) {
      setState(() {
        _downloading = false;
        _localPath = filePath;
      });
    }
    return filePath;
  }

  Future<void> _saveToGallery() async {
    try {
      final path = await _ensureDownloaded();
      await Gal.putVideo(path);
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Saved clip to Gallery!')),
      );
    } catch (e) {
      if (!mounted) return;
      setState(() => _downloading = false);
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Save failed: $e')),
      );
    }
  }

  Future<void> _shareClip() async {
    try {
      final path = await _ensureDownloaded();
      await SharePlus.instance.share(
        ShareParams(
          files: [XFile(path)],
          text: 'Created with ClipGenius AI',
        ),
      );
    } catch (e) {
      if (!mounted) return;
      setState(() => _downloading = false);
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Share failed: $e')),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: Text(widget.clipName)),
      body: Column(
        children: [
          Expanded(
            child: Center(
              child: _initialized
                  ? AspectRatio(
                      aspectRatio: _controller.value.aspectRatio,
                      child: Stack(
                        alignment: Alignment.center,
                        children: [
                          VideoPlayer(_controller),
                          GestureDetector(
                            onTap: () {
                              setState(() {
                                _controller.value.isPlaying
                                    ? _controller.pause()
                                    : _controller.play();
                              });
                            },
                            child: Container(
                              color: Colors.transparent,
                              child: !_controller.value.isPlaying
                                  ? const Icon(Icons.play_circle_fill,
                                      size: 64, color: Colors.white70)
                                  : const SizedBox.expand(),
                            ),
                          ),
                        ],
                      ),
                    )
                  : const CircularProgressIndicator(),
            ),
          ),
          if (_initialized)
            VideoProgressIndicator(
              _controller,
              allowScrubbing: true,
              colors: const VideoProgressColors(
                playedColor: AppTheme.primary,
                bufferedColor: Colors.white24,
              ),
            ),
          if (_downloading)
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
              child: LinearProgressIndicator(
                value: _downloadPct > 0 ? _downloadPct : null,
              ),
            ),
          Padding(
            padding: const EdgeInsets.all(16),
            child: Row(
              children: [
                Expanded(
                  child: FilledButton.icon(
                    onPressed: _downloading ? null : _saveToGallery,
                    icon: const Icon(Icons.download),
                    label: const Text('Save to Gallery'),
                  ),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: OutlinedButton.icon(
                    onPressed: _downloading ? null : _shareClip,
                    icon: const Icon(Icons.share),
                    label: const Text('Share'),
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}
