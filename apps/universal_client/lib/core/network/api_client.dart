import 'dart:convert';
import 'dart:typed_data';

import 'package:dio/dio.dart';
import 'package:supabase_flutter/supabase_flutter.dart';
import 'package:web_socket_channel/web_socket_channel.dart';

import '../models/task_models.dart';

const _apiBaseUrl = String.fromEnvironment(
  'API_BASE_URL',
  defaultValue: 'http://localhost:8000',
);
const _apiAuthToken = String.fromEnvironment('API_AUTH_TOKEN');
const _supabaseUrl = String.fromEnvironment('SUPABASE_URL');
const _supabasePublishableKey = String.fromEnvironment(
  'SUPABASE_PUBLISHABLE_KEY',
);
const supabaseAuthConfigured =
    _supabaseUrl != '' && _supabasePublishableKey != '';

class ApiClient {
  ApiClient({Dio? dio}) : _dio = dio ?? _createDio() {
    _dio.interceptors.add(
      InterceptorsWrapper(
        onRequest: (options, handler) async {
          final token = accessToken;
          if (token != null && token.isNotEmpty) {
            options.headers['Authorization'] = 'Bearer $token';
          }
          handler.next(options);
        },
      ),
    );
  }

  final Dio _dio;

  Dio get dio => _dio;
  String get baseUrl => _dio.options.baseUrl;
  bool get hasAuth => accessToken?.isNotEmpty ?? false;
  bool get hasSupabaseAuth => supabaseAuthConfigured;

  String? get accessToken {
    if (supabaseAuthConfigured) {
      final session = Supabase.instance.client.auth.currentSession;
      return session?.accessToken;
    }
    return _apiAuthToken.isEmpty ? null : _apiAuthToken;
  }

  Future<Map<String, Object?>> health() async =>
      _object(await _dio.get('/health'));

  Future<GoogleCalendarStatus> googleCalendarStatus() async =>
      GoogleCalendarStatus.fromJson(
        _object(await _dio.get('/api/v1/integrations/google/status')),
      );

  Future<Uri> beginGoogleCalendarAuthorization() async {
    final result = _object(
      await _dio.post('/api/v1/integrations/google/authorize'),
    );
    final uri = Uri.parse(result['authorization_url'] as String);
    if (uri.scheme != 'https' || uri.host != 'accounts.google.com') {
      throw const FormatException('Invalid authorization endpoint');
    }
    return uri;
  }

  Future<void> disconnectGoogleCalendar() async {
    await _dio.post('/api/v1/integrations/google/disconnect');
  }

  Future<GmailStatus> googleGmailStatus() async => GmailStatus.fromJson(
    _object(await _dio.get('/api/v1/integrations/gmail/status')),
  );

  Future<void> setGmailConsent({
    required bool access,
    required bool aiProcessing,
  }) async {
    await _dio.post(
      '/api/v1/integrations/gmail/consent',
      data: {'access': access, 'ai_processing': aiProcessing},
    );
  }

  Future<Uri> beginGoogleGmailAuthorization() async {
    final result = _object(
      await _dio.post('/api/v1/integrations/gmail/authorize'),
    );
    final uri = Uri.parse(result['authorization_url'] as String);
    if (uri.scheme != 'https' || uri.host != 'accounts.google.com') {
      throw const FormatException('Invalid authorization endpoint');
    }
    return uri;
  }

  Future<void> disconnectGoogleGmail() async {
    await _dio.post('/api/v1/integrations/gmail/disconnect');
  }

  Future<ComputerUseSession> computerUseSession() async =>
      ComputerUseSession.fromJson(
        _object(await _dio.get('/api/v1/integrations/computer-use/session')),
      );

  Future<ComputerUseSession> connectComputerUse({
    int durationMinutes = 15,
  }) async => ComputerUseSession.fromJson(
    _object(
      await _dio.post(
        '/api/v1/integrations/computer-use/session',
        data: {
          'application': 'notepad',
          'duration_minutes': durationMinutes,
          'confirm_local_control': true,
        },
      ),
    ),
  );

  Future<ComputerUseSession> disconnectComputerUse() async =>
      ComputerUseSession.fromJson(
        _object(await _dio.delete('/api/v1/integrations/computer-use/session')),
      );

  Future<List<ComputerUseTarget>> getComputerUseTargets() async {
    final response = _object(
      await _dio.get('/api/v1/integrations/computer-use/notepad-targets'),
    );
    return (response['items'] as List<Object?>? ?? const [])
        .map((item) => ComputerUseTarget.fromJson(_asMap(item)))
        .toList(growable: false);
  }

  Future<void> selectComputerUseTarget(String candidateId) async {
    await _dio.post(
      '/api/v1/integrations/computer-use/notepad-targets/$candidateId/select',
      data: {'confirm': true},
    );
  }

  Future<TaskSnapshot> reconcileGmailSend(String taskId) async =>
      TaskSnapshot.fromJson(
        _object(await _dio.post('/api/v1/tasks/$taskId/gmail/reconcile')),
      );

  Future<TaskSnapshot> reconcileMovieBooking(String taskId) async =>
      TaskSnapshot.fromJson(
        _object(
          await _dio.post('/api/v1/tasks/$taskId/movie-booking/reconcile'),
        ),
      );

  Future<String> getThemePreference() async =>
      (_object(await _dio.get('/api/v1/preferences'))['theme'] as String?) ??
      'system';

  Future<void> setThemePreference(String theme) async {
    await _dio.put('/api/v1/preferences', data: {'theme': theme});
  }

  Future<TaskSnapshot> submitCommand(CommandRequest request) async =>
      TaskSnapshot.fromJson(
        _object(
          await _dio.post(
            '/api/v1/agent/commands',
            data: request.toJson(),
            options: Options(receiveTimeout: const Duration(seconds: 660)),
          ),
        ),
      );

  Future<TaskSnapshot> getTask(String taskId) async =>
      TaskSnapshot.fromJson(_object(await _dio.get('/api/v1/tasks/$taskId')));

  Future<List<TaskSnapshot>> getTasks() async {
    final response = _object(await _dio.get('/api/v1/tasks'));
    return (response['items'] as List<Object?>? ?? const [])
        .map((item) => TaskSnapshot.fromJson(_asMap(item)))
        .toList(growable: false);
  }

  Future<List<ApprovalInboxItem>> getApprovals() async {
    final response = _object(await _dio.get('/api/v1/approvals'));
    return (response['items'] as List<Object?>? ?? const [])
        .map((item) => ApprovalInboxItem.fromJson(_asMap(item)))
        .toList(growable: false);
  }

  Future<List<TaskEventEnvelope>> getEvents() async {
    final response = _object(await _dio.get('/api/v1/events'));
    return (response['items'] as List<Object?>? ?? const [])
        .map((item) => TaskEventEnvelope.fromJson(_asMap(item)))
        .toList(growable: false);
  }

  Future<TaskSnapshot> decideApproval(
    String approvalId, {
    required bool approve,
    required String idempotencyKey,
    bool confirmRepeat = false,
  }) async => TaskSnapshot.fromJson(
    _object(
      await _dio.post(
        '/api/v1/approvals/$approvalId/decision',
        data: {
          'decision': approve ? 'approve' : 'reject',
          'idempotency_key': idempotencyKey,
          'confirm_repeat': confirmRepeat,
        },
        options: Options(receiveTimeout: const Duration(seconds: 90)),
      ),
    ),
  );

  Future<TaskSnapshot> cancelTask(String taskId) async => TaskSnapshot.fromJson(
    _object(await _dio.post('/api/v1/tasks/$taskId/cancel')),
  );

  Future<TaskSnapshot> controlBrowserTask(
    String taskId, {
    required String action,
    bool saveSession = false,
  }) async => TaskSnapshot.fromJson(
    _object(
      await _dio.post(
        '/api/v1/tasks/$taskId/browser-control',
        data: {'action': action, 'save_session': saveSession},
      ),
    ),
  );

  Future<TaskSnapshot> sendBrowserInput(
    String taskId,
    Map<String, Object?> input,
  ) async => TaskSnapshot.fromJson(
    _object(
      await _dio.post('/api/v1/tasks/$taskId/browser-input', data: input),
    ),
  );

  Future<Uint8List> getBrowserPrivateFrame(String taskId) async {
    final response = await _dio.get<List<int>>(
      '/api/v1/tasks/$taskId/browser-private-frame',
      options: Options(responseType: ResponseType.bytes),
    );
    return Uint8List.fromList(response.data ?? const []);
  }

  Future<List<BrowserSavedSession>> getBrowserSavedSessions() async {
    final response = _object(await _dio.get('/api/v1/browser-sessions'));
    final items = response['items'] as List<Object?>? ?? const [];
    return items
        .whereType<Map>()
        .map(
          (item) => BrowserSavedSession.fromJson(
            item.map((key, value) => MapEntry(key.toString(), value)),
          ),
        )
        .toList(growable: false);
  }

  Future<void> deleteBrowserSavedSession(String sessionId) async {
    await _dio.delete('/api/v1/browser-sessions/$sessionId');
  }

  Future<TaskSnapshot> useBrowserSavedSession(
    String taskId,
    String sessionId,
  ) async => TaskSnapshot.fromJson(
    _object(
      await _dio.post(
        '/api/v1/tasks/$taskId/browser-saved-session',
        data: {'session_id': sessionId},
      ),
    ),
  );

  Future<Uint8List> getBrowserScreenshot(
    String taskId,
    String screenshotId,
  ) async {
    final response = await _dio.get<List<int>>(
      '/api/v1/tasks/$taskId/browser-screenshots/$screenshotId',
      options: Options(responseType: ResponseType.bytes),
    );
    return Uint8List.fromList(response.data ?? const []);
  }

  Future<String> requestEventTicket(String taskId) async {
    final response = _object(
      await _dio.post('/api/v1/events/ticket', data: {'task_id': taskId}),
    );
    return response['ticket'] as String;
  }

  Uri eventUri(String taskId, int afterSequence) {
    final base = Uri.parse(baseUrl);
    return base.replace(
      scheme: base.scheme == 'https' ? 'wss' : 'ws',
      path: '/api/v1/tasks/$taskId/events',
      queryParameters: {'after_sequence': '$afterSequence'},
    );
  }

  Future<WebSocketChannel> connectTaskEvents(
    String taskId,
    int afterSequence,
  ) async {
    final ticket = await requestEventTicket(taskId);
    final channel = WebSocketChannel.connect(eventUri(taskId, afterSequence));
    await channel.ready;
    channel.sink.add(jsonEncode({'ticket': ticket}));
    return channel;
  }

  static Dio _createDio() => Dio(
    BaseOptions(
      baseUrl: _apiBaseUrl,
      connectTimeout: const Duration(seconds: 12),
      sendTimeout: const Duration(seconds: 20),
      receiveTimeout: const Duration(seconds: 45),
      headers: const {'Accept': 'application/json'},
    ),
  );
}

Map<String, Object?> _object(Response<dynamic> response) =>
    _asMap(response.data);

Map<String, Object?> _asMap(Object? value) {
  if (value is Map) {
    return value.map((key, value) => MapEntry(key.toString(), value));
  }
  return const {};
}

class GoogleCalendarStatus {
  const GoogleCalendarStatus({required this.connected, required this.scopes});
  final bool connected;
  final List<String> scopes;

  factory GoogleCalendarStatus.fromJson(Map<String, Object?> json) =>
      GoogleCalendarStatus(
        connected: json['connected'] == true,
        scopes: (json['granted_scopes'] as List<Object?>? ?? const [])
            .whereType<String>()
            .toList(),
      );
}

class ComputerUseSession {
  const ComputerUseSession({
    required this.deviceId,
    required this.application,
    required this.grantedActions,
    required this.active,
    required this.emergencyStopHotkey,
    this.expiresAt,
  });

  final String deviceId;
  final String application;
  final List<String> grantedActions;
  final bool active;
  final String emergencyStopHotkey;
  final DateTime? expiresAt;

  factory ComputerUseSession.fromJson(Map<String, Object?> json) =>
      ComputerUseSession(
        deviceId: json['device_id'] as String? ?? '',
        application: json['application'] as String? ?? 'notepad',
        grantedActions: (json['granted_actions'] as List<Object?>? ?? const [])
            .whereType<String>()
            .toList(growable: false),
        active: json['active'] == true,
        emergencyStopHotkey:
            json['emergency_stop_hotkey'] as String? ?? 'Ctrl+Alt+F12',
        expiresAt: DateTime.tryParse(json['expires_at'] as String? ?? ''),
      );
}

class ComputerUseTarget {
  const ComputerUseTarget({
    required this.id,
    required this.windowId,
    required this.windowTitle,
    required this.tabTitle,
    required this.tabCount,
  });

  final String id;
  final int windowId;
  final String windowTitle;
  final String tabTitle;
  final int tabCount;

  factory ComputerUseTarget.fromJson(Map<String, Object?> json) =>
      ComputerUseTarget(
        id: json['candidate_id'] as String? ?? '',
        windowId: json['window_id'] as int? ?? 0,
        windowTitle: json['window_title'] as String? ?? 'Notepad',
        tabTitle: json['tab_title'] as String? ?? 'Untitled document',
        tabCount: json['tab_count'] as int? ?? 0,
      );
}

class GmailStatus {
  const GmailStatus({
    required this.connected,
    required this.scopes,
    required this.authorizationConfigured,
    required this.accessConsent,
    required this.aiProcessingEnabled,
    required this.aiProcessingConsent,
    required this.contentProcessingAvailable,
    required this.syntheticTestOnly,
    this.syntheticTestLabel,
    this.syntheticTestMarker,
  });

  final bool connected;
  final List<String> scopes;
  final bool authorizationConfigured;
  final bool accessConsent;
  final bool aiProcessingEnabled;
  final bool aiProcessingConsent;
  final bool contentProcessingAvailable;
  final bool syntheticTestOnly;
  final String? syntheticTestLabel;
  final String? syntheticTestMarker;

  factory GmailStatus.fromJson(Map<String, Object?> json) => GmailStatus(
    connected: json['connected'] == true,
    scopes: (json['granted_scopes'] as List<Object?>? ?? const [])
        .whereType<String>()
        .toList(growable: false),
    authorizationConfigured: json['authorization_configured'] == true,
    accessConsent: json['access_consent'] == true,
    aiProcessingEnabled: json['ai_processing_enabled'] == true,
    aiProcessingConsent: json['ai_processing_consent'] == true,
    contentProcessingAvailable: json['content_processing_available'] == true,
    syntheticTestOnly: json['synthetic_test_only'] == true,
    syntheticTestLabel: json['synthetic_test_label'] as String?,
    syntheticTestMarker: json['synthetic_test_marker'] as String?,
  );
}
