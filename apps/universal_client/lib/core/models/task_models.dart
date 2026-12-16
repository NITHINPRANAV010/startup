enum TaskStatus {
  created,
  planning,
  waitingForInput,
  waitingForApproval,
  executing,
  verifying,
  verificationPending,
  outcomeUnknown,
  completed,
  failed,
  cancelled,
  rejected,
  unknown,
}

Map<String, Object?> _asObjectMap(Object? value) {
  if (value is Map) {
    return value.map((key, value) => MapEntry(key.toString(), value));
  }
  return const {};
}

class CommandRequest {
  const CommandRequest({required this.command, required this.requestId});

  final String command;
  final String requestId;

  Map<String, Object?> toJson() => {
    'command': command,
    'client_request_id': requestId,
  };
}

class TaskStep {
  const TaskStep({required this.title, required this.detail});

  final String title;
  final String detail;

  factory TaskStep.fromJson(Map<String, Object?> json) => TaskStep(
    title: json['title'] as String? ?? '',
    detail: json['detail'] as String? ?? '',
  );

  Map<String, Object?> toJson() => {'title': title, 'detail': detail};
}

class CalendarEventPreview {
  const CalendarEventPreview({
    required this.title,
    required this.dateLabel,
    required this.timeLabel,
    required this.attendees,
    this.location,
  });

  final String title;
  final String dateLabel;
  final String timeLabel;
  final List<String> attendees;
  final String? location;

  factory CalendarEventPreview.fromJson(Map<String, Object?> json) =>
      CalendarEventPreview(
        title: json['title'] as String? ?? '',
        dateLabel: json['date_label'] as String? ?? '',
        timeLabel: json['time_label'] as String? ?? '',
        attendees: (json['attendees'] as List<Object?>? ?? const [])
            .whereType<String>()
            .toList(growable: false),
        location: json['location'] as String?,
      );

  factory CalendarEventPreview.fromAction(Map<String, Object?> action) {
    final start = _wallClockParts(action['start_at'] as String? ?? '');
    final end = _wallClockParts(action['end_at'] as String? ?? '');
    final timeLabel = start == null
        ? ''
        : '${start.time}${end == null ? '' : ' – ${end.time}'} · ${action['timezone'] ?? ''}';
    return CalendarEventPreview(
      title: action['title'] as String? ?? 'Calendar event',
      dateLabel: start?.date ?? '',
      timeLabel: timeLabel,
      attendees: (action['attendees'] as List<Object?>? ?? const [])
          .whereType<String>()
          .toList(growable: false),
      location: action['location'] as String?,
    );
  }

  Map<String, Object?> toJson() => {
    'title': title,
    'date_label': dateLabel,
    'time_label': timeLabel,
    'attendees': attendees,
    if (location != null) 'location': location,
  };
}

({String date, String time})? _wallClockParts(String value) {
  final match = RegExp(r'^(\d{4}-\d{2}-\d{2})[T ](\d{2}):(\d{2})')
      .firstMatch(value);
  if (match == null) return null;
  return (date: match.group(1)!, time: '${match.group(2)}:${match.group(3)}');
}

class ApprovalSummary {
  const ApprovalSummary({
    required this.id,
    required this.action,
    required this.parameters,
    required this.expiresAt,
    required this.status,
  });

  final String id;
  final String action;
  final Map<String, Object?> parameters;
  final DateTime expiresAt;
  final String status;

  factory ApprovalSummary.fromJson(Map<String, Object?> json) =>
      ApprovalSummary(
        id: json['approval_id'] as String? ?? '',
        action: json['action'] as String? ?? '',
        parameters: _asObjectMap(json['parameters']),
        expiresAt:
            DateTime.tryParse(json['expires_at'] as String? ?? '') ??
            DateTime.fromMillisecondsSinceEpoch(0, isUtc: true),
        status: json['status'] as String? ?? 'unknown',
      );
}

class ApprovalInboxItem {
  const ApprovalInboxItem({
    required this.id,
    required this.taskId,
    required this.action,
    required this.parameters,
    required this.expiresAt,
    required this.status,
  });

  final String id;
  final String taskId;
  final String action;
  final Map<String, Object?> parameters;
  final DateTime expiresAt;
  final String status;

  factory ApprovalInboxItem.fromJson(Map<String, Object?> json) =>
      ApprovalInboxItem(
        id: json['approval_id'] as String? ?? '',
        taskId: json['task_id'] as String? ?? '',
        action: json['action'] as String? ?? '',
        parameters: _asObjectMap(json['parameters']),
        expiresAt:
            DateTime.tryParse(json['expires_at'] as String? ?? '') ??
            DateTime.fromMillisecondsSinceEpoch(0, isUtc: true),
        status: json['status'] as String? ?? 'unknown',
      );
}

class TaskSnapshot {
  const TaskSnapshot({
    required this.id,
    required this.command,
    required this.status,
    required this.sequence,
    required this.steps,
    this.clientRequestId = '',
    this.summary,
    this.selectedTools = const [],
    this.result,
    this.errorCode,
    this.simulated = false,
    this.browserActive = false,
    this.browserPaused = false,
    this.browserControlMode = 'agent',
    this.browserInterventionReason,
    this.cancellationRequested = false,
    this.inputTokens = 0,
    this.outputTokens = 0,
    this.estimatedCostUsd,
    this.approval,
    this.createdAt,
    this.updatedAt,
  });

  final String id;
  final String clientRequestId;
  final String command;
  final TaskStatus status;
  final int sequence;
  final List<TaskStep> steps;
  final String? summary;
  final List<String> selectedTools;
  final Map<String, Object?>? result;
  final String? errorCode;
  final bool simulated;
  final bool browserActive;
  final bool browserPaused;
  final String browserControlMode;
  final String? browserInterventionReason;
  final bool cancellationRequested;
  final int inputTokens;
  final int outputTokens;
  final double? estimatedCostUsd;
  final ApprovalSummary? approval;
  final DateTime? createdAt;
  final DateTime? updatedAt;

  factory TaskSnapshot.fromJson(Map<String, Object?> json) {
    final statusName = json['status'] as String? ?? 'planning';
    final status = TaskStatus.values.firstWhere(
      (value) =>
          _toApiName(value.name) == statusName || value.name == statusName,
      orElse: () => TaskStatus.unknown,
    );
    final approvalJson = json['approval'];
    final steps = (json['steps'] as List<Object?>? ?? const [])
        .map((value) => TaskStep.fromJson(_asObjectMap(value)))
        .toList(growable: false);
    return TaskSnapshot(
      id: json['task_id'] as String? ?? '',
      clientRequestId: json['client_request_id'] as String? ?? '',
      command: json['command'] as String? ?? '',
      status: status,
      sequence: json['sequence'] as int? ?? 0,
      steps: steps,
      summary: json['summary'] as String?,
      selectedTools: (json['selected_tools'] as List<Object?>? ?? const [])
          .whereType<String>()
          .toList(growable: false),
      result: json['result'] == null ? null : _asObjectMap(json['result']),
      errorCode: json['error_code'] as String?,
      simulated: json['simulated'] as bool? ?? false,
      browserActive: json['browser_active'] as bool? ?? false,
      browserPaused: json['browser_paused'] as bool? ?? false,
      browserControlMode: json['browser_control_mode'] as String? ?? 'agent',
      browserInterventionReason: json['browser_intervention_reason'] as String?,
      cancellationRequested: json['cancellation_requested'] as bool? ?? false,
      inputTokens: json['input_tokens'] as int? ?? 0,
      outputTokens: json['output_tokens'] as int? ?? 0,
      estimatedCostUsd: (json['estimated_cost_usd'] as num?)?.toDouble(),
      approval: approvalJson == null
          ? null
          : ApprovalSummary.fromJson(_asObjectMap(approvalJson)),
      createdAt: DateTime.tryParse(json['created_at'] as String? ?? ''),
      updatedAt: DateTime.tryParse(json['updated_at'] as String? ?? ''),
    );
  }

  TaskSnapshot copyWith({String? summary}) => TaskSnapshot(
    id: id,
    clientRequestId: clientRequestId,
    command: command,
    status: status,
    sequence: sequence,
    steps: steps,
    summary: summary ?? this.summary,
    selectedTools: selectedTools,
    result: result,
    errorCode: errorCode,
    simulated: simulated,
    browserActive: browserActive,
    browserPaused: browserPaused,
    browserControlMode: browserControlMode,
    browserInterventionReason: browserInterventionReason,
    cancellationRequested: cancellationRequested,
    inputTokens: inputTokens,
    outputTokens: outputTokens,
    estimatedCostUsd: estimatedCostUsd,
    approval: approval,
    createdAt: createdAt,
    updatedAt: updatedAt,
  );

  Map<String, Object?> toJson() => {
    'task_id': id,
    'client_request_id': clientRequestId,
    'command': command,
    'status': _toApiName(status.name),
    'sequence': sequence,
    'summary': summary,
    'steps': steps.map((step) => step.toJson()).toList(growable: false),
    'selected_tools': selectedTools,
    'result': result,
    'error_code': errorCode,
    'simulated': simulated,
    'browser_active': browserActive,
    'browser_paused': browserPaused,
    'browser_control_mode': browserControlMode,
    'browser_intervention_reason': browserInterventionReason,
    'cancellation_requested': cancellationRequested,
    'input_tokens': inputTokens,
    'output_tokens': outputTokens,
    'estimated_cost_usd': estimatedCostUsd,
    'approval': approval == null
        ? null
        : {
            'approval_id': approval!.id,
            'action': approval!.action,
            'parameters': approval!.parameters,
            'expires_at': approval!.expiresAt.toUtc().toIso8601String(),
            'status': approval!.status,
          },
    'created_at': createdAt?.toUtc().toIso8601String(),
    'updated_at': updatedAt?.toUtc().toIso8601String(),
  };
}

String _toApiName(String value) => value.replaceAllMapped(
  RegExp(r'[A-Z]'),
  (match) => '_${match.group(0)!.toLowerCase()}',
);

class TaskEventEnvelope {
  const TaskEventEnvelope({
    required this.eventId,
    required this.taskId,
    required this.sequence,
    required this.occurredAt,
    required this.type,
    required this.data,
  });

  final String eventId;
  final String taskId;
  final int sequence;
  final DateTime occurredAt;
  final String type;
  final Map<String, Object?> data;

  factory TaskEventEnvelope.fromJson(Map<String, Object?> json) =>
      TaskEventEnvelope(
        eventId: json['event_id'] as String? ?? '',
        taskId: json['task_id'] as String? ?? '',
        sequence: json['sequence'] as int? ?? 0,
        occurredAt:
            DateTime.tryParse(json['occurred_at'] as String? ?? '') ??
            DateTime.fromMillisecondsSinceEpoch(0, isUtc: true),
        type: json['type'] as String? ?? 'unknown',
        data: _asObjectMap(json['data']),
      );

  Map<String, Object?> toJson() => {
    'event_id': eventId,
    'task_id': taskId,
    'sequence': sequence,
    'occurred_at': occurredAt.toUtc().toIso8601String(),
    'type': type,
    'data': data,
  };
}

class BrowserSavedSession {
  const BrowserSavedSession({
    required this.id,
    required this.site,
    required this.expiresAt,
  });

  final String id;
  final String site;
  final DateTime expiresAt;

  factory BrowserSavedSession.fromJson(Map<String, Object?> json) =>
      BrowserSavedSession(
        id: json['id'] as String? ?? '',
        site: json['site'] as String? ?? '',
        expiresAt:
            DateTime.tryParse(json['expires_at'] as String? ?? '') ??
            DateTime.fromMillisecondsSinceEpoch(0, isUtc: true),
      );
}
