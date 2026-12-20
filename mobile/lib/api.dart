import 'dart:io';
import 'dart:math';

import 'package:dio/dio.dart';

import 'config.dart';
import 'models.dart';

class ClipGeniusApi {
  Dio get _dio => Dio(
        BaseOptions(
          baseUrl: AppConfig.serverUrl,
          connectTimeout: const Duration(seconds: 25),
          receiveTimeout: const Duration(minutes: 5),
          headers: {
            if (AppConfig.authToken.isNotEmpty)
              'Authorization': 'Bearer ${AppConfig.authToken}',
          },
        ),
      );

  Future<Map<String, dynamic>> login(String email, String password) async {
    final res = await _dio.post('/api/auth/login', data: {
      'email': email.trim(),
      'password': password,
    });
    return Map<String, dynamic>.from(res.data as Map);
  }

  Future<Map<String, dynamic>> register(
      String name, String email, String password) async {
    final res = await _dio.post('/api/auth/register', data: {
      'name': name.trim(),
      'email': email.trim(),
      'password': password,
    });
    return Map<String, dynamic>.from(res.data as Map);
  }

  Future<Map<String, dynamic>> me() async {
    final res = await _dio.get('/api/auth/me');
    return Map<String, dynamic>.from(res.data as Map);
  }

  Future<Map<String, dynamic>> health() async {
    final res = await _dio.get('/api/health');
    return Map<String, dynamic>.from(res.data as Map);
  }

  Future<List<Project>> listProjects() async {
    final res = await _dio.get('/api/projects');
    final list = res.data as List;
    return list
        .whereType<Map<String, dynamic>>()
        .map(Project.fromJson)
        .toList();
  }

  Future<Project> getProject(String id) async {
    final res = await _dio.get('/api/projects/$id');
    return Project.fromJson(Map<String, dynamic>.from(res.data as Map));
  }

  Future<void> deleteProject(String id) async {
    await _dio.delete('/api/projects/$id');
  }

  Future<Project> uploadFileChunked({
    required File file,
    required String projectName,
    required void Function(double pct) onProgress,
  }) async {
    const int chunkSize = 16 * 1024 * 1024; // 16 MB chunks on mobile
    final totalSize = await file.length();
    final totalChunks = max(1, (totalSize / chunkSize).ceil());
    final filename = file.uri.pathSegments.isNotEmpty
        ? file.uri.pathSegments.last
        : 'upload.mp4';

    final initRes = await _dio.post('/api/uploads/init', data: {
      'filename': filename,
      'total_size': totalSize,
      'total_chunks': totalChunks,
      'project_name': projectName.trim().isEmpty ? filename : projectName.trim(),
    });
    final uploadId = initRes.data['upload_id'].toString();

    final raf = await file.open();
    try {
      for (int i = 0; i < totalChunks; i++) {
        final offset = i * chunkSize;
        final len = min(chunkSize, totalSize - offset);
        await raf.setPosition(offset);
        final bytes = await raf.read(len);
        final form = FormData.fromMap({
          'file': MultipartFile.fromBytes(bytes, filename: 'chunk_$i.part'),
        });
        await _dio.put(
          '/api/uploads/$uploadId/chunk',
          queryParameters: {'index': i},
          data: form,
        );
        onProgress(((i + 1) / totalChunks) * 0.95);
      }
    } finally {
      await raf.close();
    }

    final completeRes = await _dio.post('/api/uploads/$uploadId/complete');
    onProgress(1.0);
    return Project.fromJson(Map<String, dynamic>.from(completeRes.data as Map));
  }

  Future<({Project project, BackgroundTask task})> importUrl({
    required String url,
    String? name,
    String quality = '720p',
  }) async {
    final res = await _dio.post('/api/projects/import-url', data: {
      'url': url,
      if (name != null && name.trim().isNotEmpty) 'name': name.trim(),
      'quality': quality,
    });
    final map = Map<String, dynamic>.from(res.data as Map);
    return (
      project: Project.fromJson(Map<String, dynamic>.from(map['project'] as Map)),
      task: BackgroundTask.fromJson(Map<String, dynamic>.from(map['task'] as Map)),
    );
  }

  Future<BackgroundTask> getTask(String taskId) async {
    final res = await _dio.get('/api/tasks/$taskId');
    return BackgroundTask.fromJson(Map<String, dynamic>.from(res.data as Map));
  }

  Future<void> cancelTask(String taskId) async {
    await _dio.post('/api/tasks/$taskId/cancel');
  }

  Future<BackgroundTask> analyzeProject(
    String projectId, {
    int targetDuration = 45,
    int maxHighlights = 8,
    bool fullTranscribe = false,
  }) async {
    final res = await _dio.post('/api/projects/$projectId/analyze', data: {
      'target_duration': targetDuration,
      'max_highlights': maxHighlights,
      'full_transcribe': fullTranscribe,
    });
    return BackgroundTask.fromJson(Map<String, dynamic>.from(res.data as Map));
  }

  Future<List<Highlight>> listHighlights(
    String projectId, {
    String sort = 'score',
  }) async {
    final res = await _dio.get(
      '/api/projects/$projectId/highlights',
      queryParameters: {'sort': sort},
    );
    final list = res.data as List;
    return list
        .whereType<Map<String, dynamic>>()
        .map(Highlight.fromJson)
        .toList();
  }

  Future<ClipProject> createClip(
    String projectId, {
    String? highlightId,
    String? name,
    double? startSec,
    double? endSec,
    String layout = 'facecam_top_gameplay_bottom',
    String aspectRatio = '9:16',
  }) async {
    final res = await _dio.post('/api/projects/$projectId/clips', data: {
      if (highlightId != null) 'highlight_id': highlightId,
      if (name != null) 'name': name,
      if (startSec != null) 'start_sec': startSec,
      if (endSec != null) 'end_sec': endSec,
      'layout': layout,
      'aspect_ratio': aspectRatio,
    });
    return ClipProject.fromJson(Map<String, dynamic>.from(res.data as Map));
  }

  Future<ClipProject> getClip(String clipId) async {
    final res = await _dio.get('/api/clips/$clipId');
    return ClipProject.fromJson(Map<String, dynamic>.from(res.data as Map));
  }

  Future<ClipProject> updateClip(
    String clipId,
    Map<String, dynamic> patch,
  ) async {
    final res = await _dio.patch('/api/clips/$clipId', data: patch);
    return ClipProject.fromJson(Map<String, dynamic>.from(res.data as Map));
  }

  Future<ClipProject> detectRegions(String clipId) async {
    final res = await _dio.post(
      '/api/clips/$clipId/detect-regions',
      data: {'apply': true},
    );
    final map = Map<String, dynamic>.from(res.data as Map);
    if (map['clip'] is Map<String, dynamic>) {
      return ClipProject.fromJson(map['clip'] as Map<String, dynamic>);
    }
    return getClip(clipId);
  }

  Future<String> previewFrame(
    String clipId, {
    double? timestampSec,
    String? layout,
    double? splitRatio,
    CropRegion? facecamCrop,
    CropRegion? gameplayCrop,
  }) async {
    final res = await _dio.post('/api/clips/$clipId/preview-frame', data: {
      if (timestampSec != null) 'timestamp_sec': timestampSec,
      if (layout != null) 'layout': layout,
      if (splitRatio != null) 'split_ratio': splitRatio,
      if (facecamCrop != null) 'facecam_crop': facecamCrop.toJson(),
      if (gameplayCrop != null) 'gameplay_crop': gameplayCrop.toJson(),
    });
    return (res.data['preview_url'] ?? '').toString();
  }

  Future<BackgroundTask> startTracking(String clipId) async {
    final res = await _dio.post('/api/clips/$clipId/track');
    return BackgroundTask.fromJson(Map<String, dynamic>.from(res.data as Map));
  }

  Future<ClipProject> acceptTrackingSuggestions(String clipId) async {
    final res = await _dio.post('/api/clips/$clipId/keyframes/accept-suggestions');
    return ClipProject.fromJson(Map<String, dynamic>.from(res.data as Map));
  }

  Future<ClipProject> generateSubtitles(
    String clipId, {
    String preset = 'bold_pop',
    int maxWords = 4,
  }) async {
    final res = await _dio.post(
      '/api/clips/$clipId/subtitles/generate',
      queryParameters: {'preset': preset, 'max_words': maxWords},
    );
    return ClipProject.fromJson(Map<String, dynamic>.from(res.data as Map));
  }

  Future<ClipProject> saveSubtitles(
    String clipId,
    List<SubtitleCue> cues,
  ) async {
    final res = await _dio.patch(
      '/api/clips/$clipId/subtitles',
      data: {'subtitles_json': cues.map((c) => c.toJson()).toList()},
    );
    return ClipProject.fromJson(Map<String, dynamic>.from(res.data as Map));
  }

  Future<({ExportRecord export, BackgroundTask task})> exportClip(
    String clipId, {
    String preset = 'standard',
  }) async {
    final res = await _dio.post('/api/clips/$clipId/export', data: {
      'preset': preset,
    });
    final map = Map<String, dynamic>.from(res.data as Map);
    return (
      export: ExportRecord.fromJson(Map<String, dynamic>.from(map['export'] as Map)),
      task: BackgroundTask.fromJson(Map<String, dynamic>.from(map['task'] as Map)),
    );
  }

  Future<List<ExportRecord>> listExports(String clipId) async {
    final res = await _dio.get(
      '/api/exports',
      queryParameters: {'clip_id': clipId},
    );
    final list = res.data as List;
    return list
        .whereType<Map<String, dynamic>>()
        .map(ExportRecord.fromJson)
        .toList();
  }

  Future<void> downloadToFile(
    String urlPath,
    String savePath,
    void Function(double pct) onProgress,
  ) async {
    await _dio.download(
      AppConfig.mediaUrl(urlPath),
      savePath,
      onReceiveProgress: (received, total) {
        if (total > 0) {
          onProgress(received / total);
        }
      },
    );
  }

  Future<Map<String, dynamic>> getSettings() async {
    final res = await _dio.get('/api/settings');
    return Map<String, dynamic>.from(res.data as Map);
  }

  Future<Map<String, dynamic>> getBillingStatus() async {
    final res = await _dio.get('/api/billing/status');
    return Map<String, dynamic>.from(res.data as Map);
  }

  Future<Map<String, dynamic>> updateSettings(Map<String, dynamic> patch) async {
    final res = await _dio.patch('/api/settings', data: patch);
    return Map<String, dynamic>.from(res.data as Map);
  }
}
