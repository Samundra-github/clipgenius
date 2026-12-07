class Project {
  final String id;
  final String name;
  final String status;
  final String? sourceUrl;
  final double durationSec;
  final int width;
  final int height;
  final double fps;
  final int fileSizeBytes;
  final String? thumbnailUrl;
  final String? proxyUrl;
  final int highlightsCount;
  final int clipsCount;
  final String? createdAt;

  Project({
    required this.id,
    required this.name,
    required this.status,
    this.sourceUrl,
    required this.durationSec,
    required this.width,
    required this.height,
    required this.fps,
    required this.fileSizeBytes,
    this.thumbnailUrl,
    this.proxyUrl,
    this.highlightsCount = 0,
    this.clipsCount = 0,
    this.createdAt,
  });

  factory Project.fromJson(Map<String, dynamic> j) {
    return Project(
      id: (j['id'] ?? '').toString(),
      name: (j['name'] ?? 'Untitled Project').toString(),
      status: (j['status'] ?? 'ready').toString(),
      sourceUrl: j['source_url']?.toString(),
      durationSec: (j['duration_sec'] as num?)?.toDouble() ?? 0.0,
      width: (j['width'] as num?)?.toInt() ?? 0,
      height: (j['height'] as num?)?.toInt() ?? 0,
      fps: (j['fps'] as num?)?.toDouble() ?? 30.0,
      fileSizeBytes: (j['file_size_bytes'] as num?)?.toInt() ?? 0,
      thumbnailUrl: j['thumbnail_url']?.toString(),
      proxyUrl: j['proxy_url']?.toString(),
      highlightsCount: (j['highlights_count'] as num?)?.toInt() ?? 0,
      clipsCount: (j['clips_count'] as num?)?.toInt() ?? 0,
      createdAt: j['created_at']?.toString(),
    );
  }
}

class BackgroundTask {
  final String id;
  final String kind;
  final String status;
  final double progress;
  final String? message;
  final String? error;
  final Map<String, dynamic>? result;

  BackgroundTask({
    required this.id,
    required this.kind,
    required this.status,
    required this.progress,
    this.message,
    this.error,
    this.result,
  });

  bool get isTerminal =>
      status == 'completed' || status == 'failed' || status == 'cancelled';

  factory BackgroundTask.fromJson(Map<String, dynamic> j) {
    return BackgroundTask(
      id: (j['id'] ?? '').toString(),
      kind: (j['kind'] ?? '').toString(),
      status: (j['status'] ?? 'pending').toString(),
      progress: (j['progress'] as num?)?.toDouble() ?? 0.0,
      message: j['message']?.toString(),
      error: j['error']?.toString(),
      result: j['result'] is Map<String, dynamic>
          ? j['result'] as Map<String, dynamic>
          : null,
    );
  }
}

class Highlight {
  final String id;
  final String projectId;
  final double startSec;
  final double endSec;
  final double durationSec;
  final double viralScore;
  final String title;
  final String summary;
  final String reason;
  final String transcriptPreview;
  final String? thumbnailUrl;

  Highlight({
    required this.id,
    required this.projectId,
    required this.startSec,
    required this.endSec,
    required this.durationSec,
    required this.viralScore,
    required this.title,
    required this.summary,
    required this.reason,
    required this.transcriptPreview,
    this.thumbnailUrl,
  });

  factory Highlight.fromJson(Map<String, dynamic> j) {
    final s = (j['start_sec'] as num?)?.toDouble() ?? 0.0;
    final e = (j['end_sec'] as num?)?.toDouble() ?? 0.0;
    return Highlight(
      id: (j['id'] ?? '').toString(),
      projectId: (j['project_id'] ?? '').toString(),
      startSec: s,
      endSec: e,
      durationSec: (j['duration_sec'] as num?)?.toDouble() ?? (e - s),
      viralScore: (j['viral_score'] as num?)?.toDouble() ?? 0.0,
      title: (j['title'] ?? 'Viral Moment').toString(),
      summary: (j['summary'] ?? '').toString(),
      reason: (j['reason'] ?? '').toString(),
      transcriptPreview: (j['transcript_preview'] ?? '').toString(),
      thumbnailUrl: j['thumbnail_url']?.toString(),
    );
  }
}

class CropRegion {
  final double x;
  final double y;
  final double w;
  final double h;

  const CropRegion({
    required this.x,
    required this.y,
    required this.w,
    required this.h,
  });

  factory CropRegion.fromJson(Map<String, dynamic>? j, CropRegion fallback) {
    if (j == null) return fallback;
    return CropRegion(
      x: (j['x'] as num?)?.toDouble() ?? fallback.x,
      y: (j['y'] as num?)?.toDouble() ?? fallback.y,
      w: (j['w'] as num?)?.toDouble() ?? fallback.w,
      h: (j['h'] as num?)?.toDouble() ?? fallback.h,
    );
  }

  Map<String, dynamic> toJson() => {'x': x, 'y': y, 'w': w, 'h': h};
}

class SubtitleCue {
  final double start;
  final double end;
  String text;
  final List<dynamic> words;

  SubtitleCue({
    required this.start,
    required this.end,
    required this.text,
    this.words = const [],
  });

  factory SubtitleCue.fromJson(Map<String, dynamic> j) {
    return SubtitleCue(
      start: (j['start'] as num?)?.toDouble() ?? 0.0,
      end: (j['end'] as num?)?.toDouble() ?? 0.0,
      text: (j['text'] ?? '').toString(),
      words: j['words'] is List ? List<dynamic>.from(j['words'] as List) : const [],
    );
  }

  Map<String, dynamic> toJson() => {
        'start': start,
        'end': end,
        'text': text,
        'words': words,
      };
}

class ClipProject {
  final String id;
  final String projectId;
  final String name;
  final double startSec;
  final double endSec;
  final String layout;
  final String aspectRatio;
  final String splitPreset;
  final double splitRatio;
  final CropRegion facecamCrop;
  final CropRegion gameplayCrop;
  final bool subtitlesEnabled;
  final String subtitlePreset;
  final List<SubtitleCue> subtitles;
  final double gameAudioVolume;
  final double voiceAudioVolume;
  final double musicVolume;
  final bool normalizeAudio;
  final bool dynamicTrackingEnabled;

  ClipProject({
    required this.id,
    required this.projectId,
    required this.name,
    required this.startSec,
    required this.endSec,
    required this.layout,
    required this.aspectRatio,
    required this.splitPreset,
    required this.splitRatio,
    required this.facecamCrop,
    required this.gameplayCrop,
    required this.subtitlesEnabled,
    required this.subtitlePreset,
    required this.subtitles,
    required this.gameAudioVolume,
    required this.voiceAudioVolume,
    required this.musicVolume,
    required this.normalizeAudio,
    required this.dynamicTrackingEnabled,
  });

  factory ClipProject.fromJson(Map<String, dynamic> j) {
    final rawSubs = j['subtitles_json'] is List
        ? j['subtitles_json'] as List
        : (j['subtitles'] is List ? j['subtitles'] as List : const []);
    return ClipProject(
      id: (j['id'] ?? '').toString(),
      projectId: (j['project_id'] ?? '').toString(),
      name: (j['name'] ?? 'Untitled Clip').toString(),
      startSec: (j['start_sec'] as num?)?.toDouble() ?? 0.0,
      endSec: (j['end_sec'] as num?)?.toDouble() ?? 30.0,
      layout: (j['layout'] ?? 'facecam_top_gameplay_bottom').toString(),
      aspectRatio: (j['aspect_ratio'] ?? '9:16').toString(),
      splitPreset: (j['split_preset'] ?? '40/60').toString(),
      splitRatio: (j['split_ratio'] as num?)?.toDouble() ?? 0.4,
      facecamCrop: CropRegion.fromJson(
        j['facecam_crop'] is Map<String, dynamic>
            ? j['facecam_crop'] as Map<String, dynamic>
            : null,
        const CropRegion(x: 0.02, y: 0.05, w: 0.28, h: 0.35),
      ),
      gameplayCrop: CropRegion.fromJson(
        j['gameplay_crop'] is Map<String, dynamic>
            ? j['gameplay_crop'] as Map<String, dynamic>
            : null,
        const CropRegion(x: 0.1, y: 0.0, w: 0.8, h: 1.0),
      ),
      subtitlesEnabled: j['subtitles_enabled'] != false,
      subtitlePreset: (j['subtitle_preset'] ?? 'bold_pop').toString(),
      subtitles: rawSubs
          .whereType<Map<String, dynamic>>()
          .map(SubtitleCue.fromJson)
          .toList(),
      gameAudioVolume: (j['game_audio_volume'] as num?)?.toDouble() ?? 1.0,
      voiceAudioVolume: (j['voice_audio_volume'] as num?)?.toDouble() ?? 1.0,
      musicVolume: (j['music_volume'] as num?)?.toDouble() ?? 0.25,
      normalizeAudio: j['normalize_audio'] != false,
      dynamicTrackingEnabled: j['dynamic_tracking_enabled'] == true,
    );
  }
}

class ExportRecord {
  final String id;
  final String clipId;
  final String preset;
  final String status;
  final int width;
  final int height;
  final int fileSizeBytes;
  final String? downloadUrl;
  final String? streamUrl;
  final String? createdAt;

  ExportRecord({
    required this.id,
    required this.clipId,
    required this.preset,
    required this.status,
    required this.width,
    required this.height,
    required this.fileSizeBytes,
    this.downloadUrl,
    this.streamUrl,
    this.createdAt,
  });

  factory ExportRecord.fromJson(Map<String, dynamic> j) {
    return ExportRecord(
      id: (j['id'] ?? '').toString(),
      clipId: (j['clip_id'] ?? '').toString(),
      preset: (j['preset'] ?? 'standard').toString(),
      status: (j['status'] ?? 'pending').toString(),
      width: (j['width'] as num?)?.toInt() ?? 1080,
      height: (j['height'] as num?)?.toInt() ?? 1920,
      fileSizeBytes: (j['file_size_bytes'] as num?)?.toInt() ?? 0,
      downloadUrl: j['download_url']?.toString(),
      streamUrl: j['stream_url']?.toString(),
      createdAt: j['created_at']?.toString(),
    );
  }
}

String formatDuration(double seconds) {
  final s = seconds < 0 ? 0 : seconds.floor();
  final hrs = s ~/ 3600;
  final mins = (s % 3600) ~/ 60;
  final secs = s % 60;
  if (hrs > 0) {
    return '$hrs:${mins.toString().padLeft(2, '0')}:${secs.toString().padLeft(2, '0')}';
  }
  return '${mins.toString().padLeft(2, '0')}:${secs.toString().padLeft(2, '0')}';
}

String formatBytes(int bytes) {
  if (bytes <= 0) return '0 B';
  const units = ['B', 'KB', 'MB', 'GB', 'TB'];
  var val = bytes.toDouble();
  var idx = 0;
  while (val >= 1024 && idx < units.length - 1) {
    val /= 1024;
    idx++;
  }
  return '${val.toStringAsFixed(idx == 0 ? 0 : 1)} ${units[idx]}';
}
