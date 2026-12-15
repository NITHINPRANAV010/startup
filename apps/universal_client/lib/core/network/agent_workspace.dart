import 'dart:async';
import 'dart:convert';

import 'request_id.dart';

import 'package:dio/dio.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:web_socket_channel/web_socket_channel.dart';

import '../models/task_models.dart';
import 'api_client.dart';
import 'api_providers.dart';

final agentWorkspaceProvider =
    AsyncNotifierProvider<AgentWorkspaceController, AgentWorkspaceState>(
      AgentWorkspaceController.new,
    );

class AgentWorkspaceState {
  const AgentWorkspaceState({
    required this.backendOnline,
    required this.authReady,
    required this.aiMode,
    this.message,
    this.currentTask,
    this.tasks = const [],
    this.approvals = const [],
    this.events = const [],
    this.submitting = false,
    this.refreshing = false,
    this.duplicateApprovalId,
    this.repeatConfirmationAvailable = false,
  });

  final bool backendOnline;
  final bool authReady;
  final String aiMode;
  final String? message;
  final TaskSnapshot? currentTask;
  final List<TaskSnapshot> tasks;
  final List<ApprovalInboxItem> approvals;
  final List<TaskEventEnvelope> events;
  final bool submitting;
  final bool refreshing;
  final String? duplicateApprovalId;
  final bool repeatConfirmationAvailable;

  AgentWorkspaceState copyWith({
    bool? backendOnline,
    bool? authReady,
    String? aiMode,
    String? message,
    bool clearMessage = false,
    TaskSnapshot? currentTask,
    bool clearCurrentTask = false,
    List<TaskSnapshot>? tasks,
    List<ApprovalInboxItem>? approvals,
    List<TaskEventEnvelope>? events,
    bool? submitting,
    bool? refreshing,
    String? duplicateApprovalId,
    bool clearDuplicate = false,
    bool? repeatConfirmationAvailable,
  }) => AgentWorkspaceState(
    backendOnline: backendOnline ?? this.backendOnline,
    authReady: authReady ?? this.authReady,
    aiMode: aiMode ?? this.aiMode,
    message: clearMessage ? null : message ?? this.message,
    currentTask: clearCurrentTask ? null : currentTask ?? this.currentTask,
    tasks: tasks ?? this.tasks,
    approvals: approvals ?? this.approvals,
    events: events ?? this.events,
    submitting: submitting ?? this.submitting,
    refreshing: refreshing ?? this.refreshing,
    duplicateApprovalId: clearDuplicate
        ? null
        : duplicateApprovalId ?? this.duplicateApprovalId,
    repeatConfirmationAvailable: clearDuplicate
        ? false
        : repeatConfirmationAvailable ?? this.repeatConfirmationAvailable,
  );
}

class AgentWorkspaceController extends AsyncNotifier<AgentWorkspaceState> {
  late ApiClient _api;
  WebSocketChannel? _channel;
  StreamSubscription<Object?>? _subscription;
  bool _disposed = false;

  @override
  Future<AgentWorkspaceState> build() async {
    _api = ref.watch(apiClientProvider);
    ref.onDispose(() {
      _disposed = true;
      _subscription?.cancel();
      _channel?.sink.close();
    });
    return _load();
  }

  Future<AgentWorkspaceState> _load({
    TaskSnapshot? current,
    bool preserveResponseSummary = false,
  }) async {
    try {
      final health = await _api.health();
      final online = health['status'] == 'ok';
      final aiMode = health['ai_mode'] as String? ?? 'unknown';
      if (!_api.hasAuth) {
        return AgentWorkspaceState(
          backendOnline: online,
          authReady: false,
          aiMode: aiMode,
          currentTask: current,
          message: _api.hasSupabaseAuth
              ? 'Sign in to load your tasks.'
              : 'Configure a local development token or Supabase sign-in.',
        );
      }
      final tasks = await _api.getTasks();
      final approvals = await _api.getApprovals();
      final events = await _api.getEvents();
      final fetched = current == null ? null : await _api.getTask(current.id);
      final selected =
          preserveResponseSummary && current?.summary != null && fetched != null
          ? fetched.copyWith(summary: current!.summary)
          : fetched;
      return AgentWorkspaceState(
        backendOnline: online,
        authReady: true,
        aiMode: aiMode,
        currentTask: selected,
        tasks: tasks,
        approvals: approvals,
        events: events,
      );
    } on DioException catch (error) {
      final statusCode = error.response?.statusCode;
      final payload = error.response?.data;
      final detail = payload is Map ? payload['detail'] : null;
      final errorCode = detail is Map ? detail['code'] as String? : null;
      return AgentWorkspaceState(
        backendOnline: error.response != null,
        authReady:
            _api.hasAuth &&
            statusCode != 401 &&
            errorCode != 'auth_not_configured',
        aiMode: 'unknown',
        currentTask: current,
        message: _apiMessage(error, statusCode),
      );
    } catch (_) {
      return AgentWorkspaceState(
        backendOnline: false,
        authReady: _api.hasAuth,
        aiMode: 'unknown',
        currentTask: current,
        message: 'Could not connect to the Aster backend.',
      );
    }
  }

  Future<void> refresh() async {
    final current = state.asData?.value.currentTask;
    state = const AsyncLoading();
    state = AsyncData(await _load(current: current));
  }

  Future<void> submitCommand(String command) async {
    final previous = state.asData?.value;
    if (previous == null || !_api.hasAuth) {
      state = AsyncData(
        (previous ??
                const AgentWorkspaceState(
                  backendOnline: false,
                  authReady: false,
                  aiMode: 'unknown',
                ))
            .copyWith(message: 'Connect and sign in before submitting a task.'),
      );
      return;
    }
    state = AsyncData(previous.copyWith(submitting: true, clearMessage: true));
    final requestId = createRequestId();
    var finished = false;
    var discovering = false;
    Timer? discovery;
    discovery = Timer.periodic(const Duration(seconds: 1), (_) async {
      if (finished || discovering || _disposed) return;
      discovering = true;
      try {
        final tasks = await _api.getTasks();
        final matches = tasks.where(
          (task) => task.clientRequestId == requestId,
        );
        if (matches.isNotEmpty && !finished && !_disposed) {
          final task = matches.first;
          discovery?.cancel();
          final loaded = await _load(current: task);
          if (!finished && !_disposed) {
            state = AsyncData(loaded);
            unawaited(_subscribe(task.id, task.sequence));
          }
        }
      } catch (_) {
        // The original command response remains authoritative.
      } finally {
        discovering = false;
      }
    });
    try {
      final task = await _api.submitCommand(
        CommandRequest(command: command, requestId: requestId),
      );
      finished = true;
      discovery.cancel();
      final refreshed = await _load(
        current: task,
        preserveResponseSummary: true,
      );
      state = AsyncData(refreshed);
      unawaited(_subscribe(task.id, task.sequence));
    } on DioException catch (error) {
      finished = true;
      discovery.cancel();
      state = AsyncData(
        previous.copyWith(
          submitting: false,
          message: _apiMessage(error, error.response?.statusCode),
        ),
      );
    } catch (_) {
      finished = true;
      discovery.cancel();
      state = AsyncData(
        previous.copyWith(
          submitting: false,
          message: 'The request could not be prepared or its response could not be read. Refresh and try again.',
        ),
      );
    }
  }

  Future<void> decide(
    ApprovalInboxItem approval, {
    required bool approve,
    bool confirmRepeat = false,
  }) async {
    final previous = state.asData?.value;
    if (previous == null) return;
    state = AsyncData(previous.copyWith(refreshing: true, clearMessage: true));
    try {
      final task = await _api.decideApproval(
        approval.id,
        approve: approve,
        idempotencyKey: createRequestId(),
        confirmRepeat: confirmRepeat,
      );
      state = AsyncData(await _load(current: task));
    } on DioException catch (error) {
      final data = error.response?.data;
      final detail = data is Map ? data['detail'] : null;
      if (detail is Map && detail['code'] == 'gmail_duplicate_action_blocked') {
        state = AsyncData(
          previous.copyWith(
            refreshing: false,
            duplicateApprovalId: approval.id,
            repeatConfirmationAvailable:
                detail['repeat_confirmation_available'] == true,
            message: 'A matching email was already attempted. Review its outcome before sending again.',
          ),
        );
        return;
      }
      state = AsyncData(
        previous.copyWith(
          refreshing: false,
          message: error.response == null
              ? 'The approval response was interrupted. Check task history and Google Calendar before retrying.'
              : _apiMessage(error, error.response?.statusCode),
        ),
      );
    }
  }

  Future<void> reconcileGmailSend(String taskId) async {
    final previous = state.asData?.value;
    if (previous == null) return;
    state = AsyncData(previous.copyWith(refreshing: true, clearMessage: true));
    try {
      final task = await _api.reconcileGmailSend(taskId);
      state = AsyncData(await _load(current: task));
    } on DioException catch (error) {
      state = AsyncData(
        previous.copyWith(
          refreshing: false,
          message: _apiMessage(error, error.response?.statusCode),
        ),
      );
    }
  }

  Future<void> cancel(String taskId) async {
    final previous = state.asData?.value;
    if (previous == null) return;
    try {
      final task = await _api.cancelTask(taskId);
      state = AsyncData(await _load(current: task));
    } on DioException catch (error) {
      state = AsyncData(
        previous.copyWith(
          message: _apiMessage(error, error.response?.statusCode),
        ),
      );
    }
  }

  Future<void> selectTask(TaskSnapshot task) async {
    final previous = state.asData?.value;
    if (previous == null) return;
    state = AsyncData(await _load(current: task));
  }

  Future<void> _subscribe(String taskId, int afterSequence) async {
    await _subscription?.cancel();
    await _channel?.sink.close();
    try {
      final channel = await _api.connectTaskEvents(taskId, afterSequence);
      if (_disposed) {
        await channel.sink.close();
        return;
      }
      _channel = channel;
      _subscription = channel.stream.listen((event) {
        if (event is! String || event == '{"type":"heartbeat"}') return;
        final decoded = jsonDecode(event);
        if (decoded is! Map<String, Object?> || _disposed) return;
        unawaited(_refreshCurrent(taskId));
      }, onError: (_) => unawaited(_refreshCurrent(taskId)));
    } catch (_) {
      // REST snapshots remain authoritative; reconnecting the screen refreshes state.
    }
  }

  Future<void> _refreshCurrent(String taskId) async {
    try {
      final task = await _api.getTask(taskId);
      final latest = await _load(current: task);
      if (!_disposed) state = AsyncData(latest);
    } catch (_) {
      // Keep the last known snapshot and let the user refresh or reopen the task.
    }
  }
}

String _apiMessage(DioException error, int? statusCode) {
  final payload = error.response?.data;
  final detail = payload is Map ? payload['detail'] : null;
  final code = detail is Map ? detail['code'] as String? : null;
  return switch (code ?? statusCode?.toString()) {
    'auth_not_configured' => 'Backend authentication is not configured yet.',
    'unauthorized' ||
    'invalid_token' ||
    'invalid_identity' ||
    '401' => 'Your session is missing or expired. Sign in again.',
    'approval_expired' => 'This approval expired. The action was not run.',
    'approval_already_decided' => 'This approval was already decided.',
    'tool_permission_required' =>
      'This account does not have the required permission.',
    'integration_failed' => 'The integration failed. Check its connection and activity before retrying.',
    'gmail_reconciliation_not_available' =>
      'This send does not have an uncertain outcome to check.',
    'gmail_send_outcome_unknown' => 'Gmail did not confirm whether the message was sent. Check its status before any retry.',
    'gmail_reconnect_required' =>
      'Reconnect Gmail before asking Aster to use it.',
    'gmail_permission_missing' =>
      'The Gmail account has not granted the required permission.',
    _ =>
      error.response == null
          ? 'Could not reach the backend. Check that it is running.'
          : 'The backend returned an error. Refresh task status before retrying.',
  };
}
