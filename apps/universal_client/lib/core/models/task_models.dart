enum TaskStatus {
  planning,
  awaitingApproval,
  executing,
  verifying,
  completed,
  failed,
  cancelled,
  unknown,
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

  Map<String, Object?> toJson() => {
    'title': title,
    'date_label': dateLabel,
    'time_label': timeLabel,
    'attendees': attendees,
    if (location != null) 'location': location,
  };
}

class ApprovalRequest {
  const ApprovalRequest({
    required this.id,
    required this.action,
    required this.expiresAt,
    required this.event,
  });

  final String id;
  final String action;
  final DateTime expiresAt;
  final CalendarEventPreview event;

  factory ApprovalRequest.fromJson(Map<String, Object?> json) =>
      ApprovalRequest(
        id: json['approval_id'] as String? ?? '',
        action: json['action'] as String? ?? '',
        expiresAt:
            DateTime.tryParse(json['expires_at'] as String? ?? '') ??
            DateTime.fromMillisecondsSinceEpoch(0),
        event: CalendarEventPreview.fromJson(
          (json['event'] as Map<Object?, Object?>? ?? const {}).map(
            (key, value) => MapEntry(key.toString(), value),
          ),
        ),
      );

  Map<String, Object?> toJson() => {
    'approval_id': id,
    'action': action,
    'expires_at': expiresAt.toUtc().toIso8601String(),
    'event': event.toJson(),
  };
}

class TaskSnapshot {
  const TaskSnapshot({
    required this.id,
    required this.command,
    required this.status,
    required this.sequence,
    required this.steps,
  });

  final String id;
  final String command;
  final TaskStatus status;
  final int sequence;
  final List<TaskStep> steps;

  factory TaskSnapshot.fromJson(Map<String, Object?> json) {
    final statusName = json['status'] as String? ?? 'planning';
    final status = TaskStatus.values.firstWhere(
      (value) =>
          _toApiName(value.name) == statusName || value.name == statusName,
      orElse: () => TaskStatus.unknown,
    );
    return TaskSnapshot(
      id: json['task_id'] as String? ?? '',
      command: json['command'] as String? ?? '',
      status: status,
      sequence: json['sequence'] as int? ?? 0,
      steps: (json['steps'] as List<Object?>? ?? const [])
          .whereType<Map<Object?, Object?>>()
          .map(
            (value) => TaskStep.fromJson(
              value.map((key, value) => MapEntry(key.toString(), value)),
            ),
          )
          .toList(growable: false),
    );
  }

  Map<String, Object?> toJson() => {
    'task_id': id,
    'command': command,
    'status': _toApiName(status.name),
    'sequence': sequence,
    'steps': steps.map((step) => step.toJson()).toList(growable: false),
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
        data: (json['data'] as Map<Object?, Object?>? ?? const {}).map(
          (key, value) => MapEntry(key.toString(), value),
        ),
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
