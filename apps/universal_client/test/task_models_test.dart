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

    test('calendar action preview preserves the proposed wall time', () {
      final preview = CalendarEventPreview.fromAction({
        'title': 'Team planning',
        'start_at': '2026-12-13T18:00:00+05:30',
        'end_at': '2026-12-13T18:30:00+05:30',
        'timezone': 'Asia/Kolkata',
      });

      expect(preview.dateLabel, '2026-12-13');
      expect(preview.timeLabel, '18:00 – 18:30 · Asia/Kolkata');
    });

    test('task snapshots decode status and ordered steps', () {
      final snapshot = TaskSnapshot.fromJson({
        'task_id': 'task-1',
        'client_request_id': 'request-live-1',
        'command': 'Create a kickoff event',
        'status': 'waiting_for_approval',
        'sequence': 4,
        'steps': [
          {'title': 'Plan', 'detail': 'Prepare a draft'},
        ],
      });

      expect(snapshot.status, TaskStatus.waitingForApproval);
      expect(snapshot.sequence, 4);
      expect(snapshot.clientRequestId, 'request-live-1');
      expect(snapshot.copyWith().clientRequestId, 'request-live-1');
      expect(snapshot.steps.single.title, 'Plan');
      expect(snapshot.toJson()['status'], 'waiting_for_approval');
    });

    test('task snapshots preserve live browser control and stop state', () {
      final snapshot = TaskSnapshot.fromJson({
        'task_id': 'browser-task',
        'command': 'Inspect the controlled test site',
        'status': 'executing',
        'sequence': 7,
        'browser_active': true,
        'browser_paused': true,
        'browser_control_mode': 'takeover_required',
        'browser_intervention_reason': 'login_required',
        'cancellation_requested': false,
      });

      expect(snapshot.browserActive, isTrue);
      expect(snapshot.browserPaused, isTrue);
      expect(snapshot.browserControlMode, 'takeover_required');
      expect(snapshot.browserInterventionReason, 'login_required');
      expect(snapshot.cancellationRequested, isFalse);
      expect(snapshot.copyWith().browserPaused, isTrue);
      expect(snapshot.toJson()['browser_active'], isTrue);
      expect(
        snapshot.toJson()['browser_intervention_reason'],
        'login_required',
      );
    });

    test(
      'task snapshots preserve live model usage and optional estimated cost',
      () {
        final snapshot = TaskSnapshot.fromJson({
          'task_id': 'task-usage',
          'command': 'Plan a meeting',
          'status': 'waiting_for_input',
          'sequence': 2,
          'input_tokens': 123,
          'output_tokens': 45,
          'estimated_cost_usd': 0.00012,
        });

        expect(snapshot.inputTokens, 123);
        expect(snapshot.outputTokens, 45);
        expect(snapshot.estimatedCostUsd, 0.00012);
        expect(snapshot.toJson()['estimated_cost_usd'], 0.00012);
      },
    );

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
