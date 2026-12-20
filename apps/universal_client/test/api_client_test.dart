import 'package:dio/dio.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:universal_agentic_ai/core/models/task_models.dart';
import 'package:universal_agentic_ai/core/network/api_client.dart';

void main() {
  test(
    'submits a typed command and parses the backend task snapshot',
    () async {
      final requests = <RequestOptions>[];
      final dio = Dio(BaseOptions(baseUrl: 'https://api.example.test'))
        ..interceptors.add(
          InterceptorsWrapper(
            onRequest: (options, handler) {
              requests.add(options);
              handler.resolve(
                Response<dynamic>(
                  requestOptions: options,
                  data: _taskSnapshot(status: 'waiting_for_approval'),
                ),
              );
            },
          ),
        );
      final api = ApiClient(dio: dio);

      final task = await api.submitCommand(
        const CommandRequest(
          command: 'Schedule a project meeting tomorrow evening',
          requestId: 'command-client-001',
        ),
      );

      expect(requests.single.path, '/api/v1/agent/commands');
      expect(requests.single.data, {
        'command': 'Schedule a project meeting tomorrow evening',
        'client_request_id': 'command-client-001',
      });
      expect(task.id, 'task-1');
      expect(task.status, TaskStatus.waitingForApproval);
      expect(task.approval?.parameters['title'], 'Team planning');
      expect(task.simulated, isTrue);
    },
  );

  test('parses approval and event inbox contracts', () async {
    final dio = Dio(BaseOptions(baseUrl: 'https://api.example.test'))
      ..interceptors.add(
        InterceptorsWrapper(
          onRequest: (options, handler) {
            final data = options.path.endsWith('/approvals')
                ? {
                    'items': [
                      {
                        'approval_id': 'approval-1',
                        'task_id': 'task-1',
                        'action': 'calendar_create_event',
                        'parameters': {'title': 'Team planning'},
                        'expires_at': '2026-12-13T10:00:00Z',
                        'status': 'pending',
                      },
                    ],
                  }
                : {
                    'items': [
                      {
                        'event_id': 'event-1',
                        'task_id': 'task-1',
                        'sequence': 4,
                        'occurred_at': '2026-12-12T10:00:00Z',
                        'type': 'approval.required',
                        'data': {'simulated': true},
                      },
                    ],
                  };
            handler.resolve(
              Response<dynamic>(requestOptions: options, data: data),
            );
          },
        ),
      );
    final api = ApiClient(dio: dio);

    final approvals = await api.getApprovals();
    final events = await api.getEvents();

    expect(approvals.single.id, 'approval-1');
    expect(approvals.single.parameters['title'], 'Team planning');
    expect(events.single.type, 'approval.required');
    expect(events.single.sequence, 4);
    expect(events.single.data['simulated'], isTrue);
  });

  test('Google Calendar connection contracts reject an untrusted authorization host', () async {
    final dio = Dio(BaseOptions(baseUrl: 'https://api.example.test'))
      ..interceptors.add(
        InterceptorsWrapper(
          onRequest: (options, handler) {
            final data = options.path.endsWith('/status')
                ? {
                    'connected': true,
                    'granted_scopes': ['calendar-scope'],
                  }
                : {'authorization_url': 'https://evil.example.test/auth'};
            handler.resolve(
              Response<dynamic>(requestOptions: options, data: data),
            );
          },
        ),
      );
    final api = ApiClient(dio: dio);
    final status = await api.googleCalendarStatus();
    expect(status.connected, isTrue);
    expect(status.scopes, ['calendar-scope']);
    await expectLater(
      api.beginGoogleCalendarAuthorization(),
      throwsFormatException,
    );
  });

  test(
    'Windows Computer Use is connected only through explicit Notepad consent',
    () async {
      final requests = <RequestOptions>[];
      final dio = Dio(BaseOptions(baseUrl: 'https://api.example.test'))
        ..interceptors.add(
          InterceptorsWrapper(
            onRequest: (options, handler) {
              requests.add(options);
              handler.resolve(
                Response<dynamic>(
                  requestOptions: options,
                  data: {
                    'device_id': 'local-windows-device',
                    'application': 'notepad',
                    'granted_actions': options.method == 'DELETE'
                        ? <String>[]
                        : [
                            'computer:launch',
                            'computer:observe',
                            'computer:type',
                          ],
                    'active': options.method != 'DELETE',
                    'expires_at': '2026-12-17T10:15:00Z',
                    'emergency_stop_hotkey': 'Ctrl+Alt+F12',
                  },
                ),
              );
            },
          ),
        );
      final api = ApiClient(dio: dio);

      final status = await api.computerUseSession();
      final connected = await api.connectComputerUse();
      final disconnected = await api.disconnectComputerUse();

      expect(status.active, isTrue);
      expect(status.application, 'notepad');
      expect(connected.grantedActions, [
        'computer:launch',
        'computer:observe',
        'computer:type',
      ]);
      expect(connected.emergencyStopHotkey, 'Ctrl+Alt+F12');
      expect(disconnected.active, isFalse);
      expect(requests.map((request) => request.path), [
        '/api/v1/integrations/computer-use/session',
        '/api/v1/integrations/computer-use/session',
        '/api/v1/integrations/computer-use/session',
      ]);
      expect(requests[1].data, {
        'application': 'notepad',
        'duration_minutes': 15,
        'confirm_local_control': true,
      });
      expect(requests[2].method, 'DELETE');
    },
  );

  test(
    'manual Notepad target selection is explicit and window-scoped',
    () async {
      final requests = <RequestOptions>[];
      final dio = Dio(BaseOptions(baseUrl: 'https://api.example.test'))
        ..interceptors.add(
          InterceptorsWrapper(
            onRequest: (options, handler) {
              requests.add(options);
              handler.resolve(
                Response<dynamic>(
                  requestOptions: options,
                  data: options.method == 'GET'
                      ? {
                          'items': [
                            {
                              'candidate_id': 'opaque-window-choice',
                              'window_id': 481516,
                              'window_title': 'Untitled - Notepad',
                              'tab_title': 'Untitled',
                              'tab_count': 1,
                            },
                          ],
                        }
                      : {
                          'selected': true,
                          'window_id': 481516,
                          'window_title': 'Untitled - Notepad',
                          'tab_title': 'Untitled',
                          'expires_in_seconds': 120,
                        },
                ),
              );
            },
          ),
        );
      final api = ApiClient(dio: dio);

      final targets = await api.getComputerUseTargets();
      await api.selectComputerUseTarget(targets.single.id);

      expect(targets.single.windowId, 481516);
      expect(targets.single.tabTitle, 'Untitled');
      expect(
        requests.first.path,
        '/api/v1/integrations/computer-use/notepad-targets',
      );
      expect(
        requests.last.path,
        '/api/v1/integrations/computer-use/notepad-targets/opaque-window-choice/select',
      );
      expect(requests.last.data, {'confirm': true});
    },
  );

  test(
    'Gmail status, consent, and authorization contracts are typed and trusted',
    () async {
      final requests = <RequestOptions>[];
      final dio = Dio(BaseOptions(baseUrl: 'https://api.example.test'))
        ..interceptors.add(
          InterceptorsWrapper(
            onRequest: (options, handler) {
              requests.add(options);
              final data = options.path.endsWith('/status')
                  ? {
                      'connected': true,
                      'granted_scopes': ['gmail.readonly', 'gmail.send'],
                      'authorization_configured': true,
                      'access_consent': true,
                      'ai_processing_consent': true,
                      'ai_processing_enabled': true,
                      'content_processing_available': true,
                      'synthetic_test_only': true,
                      'synthetic_test_label': 'ASTER_SYNTHETIC_TEST',
                      'synthetic_test_marker': 'ASTER_SYNTHETIC_TEST',
                    }
                  : options.path.endsWith('/authorize')
                  ? {
                      'authorization_url': 'https://accounts.google.com/o/oauth2/v2/auth?state=test',
                    }
                  : {'access_consent': true, 'ai_processing_consent': false};
              handler.resolve(
                Response<dynamic>(requestOptions: options, data: data),
              );
            },
          ),
        );
      final api = ApiClient(dio: dio);

      final status = await api.googleGmailStatus();
      final authorization = await api.beginGoogleGmailAuthorization();
      await api.setGmailConsent(access: true, aiProcessing: false);
      await api.disconnectGoogleGmail();

      expect(status.connected, isTrue);
      expect(status.scopes, ['gmail.readonly', 'gmail.send']);
      expect(status.accessConsent, isTrue);
      expect(status.aiProcessingConsent, isTrue);
      expect(status.syntheticTestLabel, 'ASTER_SYNTHETIC_TEST');
      expect(status.syntheticTestMarker, 'ASTER_SYNTHETIC_TEST');
      expect(authorization.host, 'accounts.google.com');
      expect(requests[0].path, '/api/v1/integrations/gmail/status');
      expect(requests[2].data, {'access': true, 'ai_processing': false});
      expect(requests[3].path, '/api/v1/integrations/gmail/disconnect');
    },
  );

  test('creates ticket-authenticated websocket URI with sequence cursor', () {
    final api = ApiClient(
      dio: Dio(BaseOptions(baseUrl: 'https://api.example.test')),
    );

    expect(
      api.eventUri('task-1', 8).toString(),
      'wss://api.example.test/api/v1/tasks/task-1/events?after_sequence=8',
    );
  });
}

Map<String, Object?> _taskSnapshot({required String status}) => {
  'task_id': 'task-1',
  'command': 'Schedule a project meeting tomorrow evening',
  'status': status,
  'sequence': 5,
  'summary': 'Review the proposed event before execution.',
  'steps': [
    {
      'title': 'Calendar availability',
      'detail': 'Simulated availability check.',
    },
  ],
  'selected_tools': ['calendar_availability', 'calendar_create_event'],
  'result': null,
  'error_code': null,
  'simulated': true,
  'approval': {
    'approval_id': 'approval-1',
    'action': 'calendar_create_event',
    'parameters': {
      'title': 'Team planning',
      'start_at': '2026-12-13T18:00:00+05:30',
      'end_at': '2026-12-13T18:30:00+05:30',
      'timezone': 'Asia/Kolkata',
      'attendees': ['person@example.test'],
    },
    'expires_at': '2026-12-12T10:15:00Z',
    'status': 'pending',
  },
  'created_at': '2026-12-12T10:00:00Z',
  'updated_at': '2026-12-12T10:00:05Z',
};
