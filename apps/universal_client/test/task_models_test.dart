import 'package:flutter_test/flutter_test.dart';
import 'package:universal_agentic_ai/core/models/task_models.dart';

void main() {
  group('typed task contracts', () {
    test('command request uses the documented idempotency field', () {
      const request = CommandRequest(
        command: 'Schedule a kickoff',
        requestId: 'request-123',
      );

      expect(request.toJson(), {
        'command': 'Schedule a kickoff',
        'client_request_id': 'request-123',
      });
    });

    test('calendar previews round trip', () {
      const event = CalendarEventPreview(
        title: 'Project kickoff',
        dateLabel: 'Thursday, 18 December',
        timeLabel: '10:00 AM',
        attendees: ['Aarav'],
        location: 'Google Meet',
      );

      final decoded = CalendarEventPreview.fromJson(event.toJson());

      expect(decoded.title, event.title);
      expect(decoded.attendees, event.attendees);
      expect(decoded.location, event.location);
    });

    test('task snapshots decode status and ordered steps', () {
      final snapshot = TaskSnapshot.fromJson({
        'task_id': 'task-1',
        'command': 'Create a kickoff event',
        'status': 'awaiting_approval',
        'sequence': 4,
        'steps': [
          {'title': 'Plan', 'detail': 'Prepare a draft'},
        ],
      });

      expect(snapshot.status, TaskStatus.awaitingApproval);
      expect(snapshot.sequence, 4);
      expect(snapshot.steps.single.title, 'Plan');
      expect(snapshot.toJson()['status'], 'awaiting_approval');
    });

    test('unknown event data stays typed as an inert payload', () {
      final event = TaskEventEnvelope.fromJson({
        'event_id': 'event-1',
        'task_id': 'task-1',
        'sequence': 2,
        'occurred_at': '2026-12-12T10:00:00Z',
        'type': 'unknown.future_event',
        'data': {'value': 42},
      });

      expect(event.type, 'unknown.future_event');
      expect(event.data['value'], 42);
      expect(event.toJson()['sequence'], 2);
    });
  });
}
