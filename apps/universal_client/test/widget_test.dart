import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:universal_agentic_ai/app/aster_app.dart';
import 'package:universal_agentic_ai/core/network/agent_workspace.dart';
import 'package:universal_agentic_ai/core/models/task_models.dart';
import 'package:universal_agentic_ai/features/assistant/presentation/agent_blocks.dart';
import 'package:universal_agentic_ai/features/assistant/presentation/browser_workspace_panel.dart';
import 'package:universal_agentic_ai/features/integrations/presentation/integrations_page.dart';

class _TestWorkspaceController extends AgentWorkspaceController {
  @override
  Future<AgentWorkspaceState> build() async => const AgentWorkspaceState(
    backendOnline: false,
    authReady: false,
    aiMode: 'unknown',
    message: 'Backend is unavailable in this widget test.',
  );
}

Widget _testApp() => ProviderScope(
  overrides: [
    agentWorkspaceProvider.overrideWith(_TestWorkspaceController.new),
  ],
  child: const AsterApp(),
);

void main() {
  test('Computer Use failures explain safe recovery', () {
    final message = taskErrorMessage(
      'computer_use_new_notepad_window_unavailable',
    );
    expect(message, contains('No text was entered'));
    expect(message, contains('Existing Notepad windows were left untouched'));
    expect(message, contains('new unsaved draft'));
    expect(
      taskErrorMessage('computer_use_notepad_activation_failed'),
      contains('No text was entered'),
    );
    expect(
      taskErrorMessage('computer_use_new_notepad_window_ambiguous'),
      contains('choose the exact blank single-tab window'),
    );
  });

  testWidgets(
    'mobile browser preview shows real activity and control actions',
    (tester) async {
      tester.view.physicalSize = const Size(390, 844);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);

      var paused = false;
      var stopped = false;
      final task = TaskSnapshot(
        id: 'browser-task',
        command: 'Find information on the controlled site',
        status: TaskStatus.executing,
        sequence: 5,
        steps: const [],
        browserActive: true,
      );
      final events = [
        TaskEventEnvelope(
          eventId: 'browser-event-1',
          taskId: task.id,
          sequence: 4,
          occurredAt: DateTime.utc(2026, 12, 15),
          type: 'browser.page_observed',
          data: const {
            'title': 'Library services',
            'path': '/library',
            'url': 'https://aster-test.invalid/library',
          },
        ),
        TaskEventEnvelope(
          eventId: 'browser-event-2',
          taskId: task.id,
          sequence: 5,
          occurredAt: DateTime.utc(2026, 12, 15),
          type: 'browser.action_completed',
          data: const {'action': 'click', 'target': 'Opening hours'},
        ),
      ];

      await tester.pumpWidget(
        MaterialApp(
          home: Scaffold(
            body: ListView(
              children: [
                BrowserWorkspacePanel(
                  task: task,
                  events: events,
                  images: const {},
                  privateFrame: null,
                  savedSessions: const [],
                  compact: true,
                  onPause: () => paused = true,
                  onResume: (_) => paused = false,
                  onTakeControl: () {},
                  onPrivateInput: (_) {},
                  onUseSavedSession: (_) {},
                  onDeleteSavedSession: (_) {},
                  onStop: () => stopped = true,
                ),
              ],
            ),
          ),
        ),
      );
      await tester.pump(const Duration(milliseconds: 400));

      expect(find.text('Live browser workspace'), findsOneWidget);
      expect(find.text('Library services'), findsOneWidget);
      expect(find.textContaining('Click completed'), findsOneWidget);
      expect(find.text('Waiting for the first browser frame…'), findsOneWidget);

      await tester.tap(find.text('Pause'));
      expect(paused, isTrue);
      await tester.tap(find.text('Stop'));
      expect(stopped, isTrue);

      await tester.tap(find.byTooltip('Expand browser workspace'));
      await tester.pump();
      await tester.pump(const Duration(seconds: 1));
      expect(find.text('Browser workspace'), findsOneWidget);
    },
  );

  testWidgets(
    'browser takeover explains intervention and gives the user control',
    (tester) async {
      tester.view.physicalSize = const Size(390, 844);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);

      var tookControl = false;
      final task = TaskSnapshot(
        id: 'login-task',
        command: 'Prepare the booking',
        status: TaskStatus.waitingForInput,
        sequence: 2,
        steps: const [],
        browserActive: true,
        browserPaused: true,
        browserControlMode: 'takeover_required',
        browserInterventionReason: 'mfa_required',
      );
      await tester.pumpWidget(
        MaterialApp(
          home: Scaffold(
            body: ListView(
              children: [
                BrowserWorkspacePanel(
                  task: task,
                  events: const [],
                  images: const {},
                  privateFrame: null,
                  savedSessions: const [],
                  compact: true,
                  onPause: () {},
                  onResume: (_) {},
                  onTakeControl: () => tookControl = true,
                  onPrivateInput: (_) {},
                  onUseSavedSession: (_) {},
                  onDeleteSavedSession: (_) {},
                  onStop: () {},
                ),
              ],
            ),
          ),
        ),
      );
      await tester.pump(const Duration(milliseconds: 400));

      expect(find.textContaining('Complete the one-time code'), findsOneWidget);
      expect(find.text('Take control'), findsOneWidget);
      expect(
        find.text('Take control to open the private sign-in view.'),
        findsOneWidget,
      );
      await tester.tap(find.text('Take control'));
      expect(tookControl, isTrue);
    },
  );

  testWidgets(
    'Gmail integration clearly states consent and synthetic-only use',
    (tester) async {
      tester.view.physicalSize = const Size(900, 1000);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);

      await tester.pumpWidget(
        const ProviderScope(
          child: MaterialApp(home: Scaffold(body: IntegrationsPage())),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('Gmail'), findsOneWidget);
      expect(
        find.text('Allow Aster to access this Gmail account'),
        findsOneWidget,
      );
      expect(
        find.textContaining('Gmail access is separate from Google Calendar'),
        findsOneWidget,
      );
      expect(find.text('Connect Gmail'), findsOneWidget);
    },
  );

  testWidgets('Gmail approval preview shows exact email before send', (
    tester,
  ) async {
    var approved = false;
    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: ApprovalRequestCard(
            action: 'gmail_send_email',
            parameters: const {
              'to': ['recipient@example.test'],
              'cc': ['copy@example.test'],
              'bcc': [],
              'subject': 'Aster test subject',
              'body': 'Exact approved body',
              'attachments': [],
            },
            expiresAt: DateTime.utc(2026, 12, 14, 12),
            simulated: false,
            onDecision: (value) => approved = value,
          ),
        ),
      ),
    );

    expect(find.text('REAL GMAIL'), findsOneWidget);
    expect(
      find.byWidgetPredicate(
        (widget) =>
            widget is RichText &&
            widget.text.toPlainText().contains('recipient@example.test'),
      ),
      findsOneWidget,
    );
    expect(
      find.byWidgetPredicate(
        (widget) =>
            widget is RichText &&
            widget.text.toPlainText().contains('copy@example.test'),
      ),
      findsOneWidget,
    );
    expect(
      find.byWidgetPredicate(
        (widget) =>
            widget is RichText &&
            widget.text.toPlainText().contains('Aster test subject'),
      ),
      findsOneWidget,
    );
    expect(find.byType(SelectableText), findsOneWidget);
    expect(
      find.text('Exact approved body', skipOffstage: false),
      findsOneWidget,
    );
    expect(
      find.byWidgetPredicate(
        (widget) =>
            widget is RichText &&
            widget.text.toPlainText().contains('Attachments: None'),
      ),
      findsOneWidget,
    );
    expect(find.text('Approve and send email'), findsOneWidget);
    expect(approved, isFalse);
    await tester.tap(find.text('Approve and send email'));
    expect(approved, isTrue);
  });

  testWidgets('movie approval shows exact simulation details before checkout', (
    tester,
  ) async {
    var approved = false;
    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: ApprovalRequestCard(
            action: 'movie_booking_confirm',
            parameters: const {
              'movie_name': 'The Paper Kingdom',
              'theatre_name': 'Aster PVR Central',
              'show_date_label': 'Tomorrow',
              'showtime': '18:30',
              'seats': ['A1', 'A2'],
              'ticket_count': 2,
              'unit_price': 160,
              'total_price': 320,
              'currency': 'INR',
              'exact_action': 'Complete this synthetic booking; no real booking or payment will occur.',
            },
            expiresAt: DateTime.utc(2026, 12, 16),
            simulated: true,
            onDecision: (value) => approved = value,
          ),
        ),
      ),
    );

    expect(find.text('SIMULATED'), findsOneWidget);
    for (final expected in [
      'The Paper Kingdom',
      'Aster PVR Central',
      'A1, A2',
      '₹320',
    ]) {
      expect(
        find.byWidgetPredicate(
          (widget) =>
              widget is RichText &&
              widget.text.toPlainText().contains(expected),
        ),
        findsOneWidget,
      );
    }
    expect(find.text('SIMULATION · NO PAYMENT'), findsOneWidget);
    await tester.tap(find.text('Approve simulated action'));
    expect(approved, isTrue);
  });

  testWidgets('duplicate email needs a separate repeat confirmation', (
    tester,
  ) async {
    var repeated = false;
    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: SingleChildScrollView(
            child: ApprovalRequestCard(
              action: 'gmail_send_email',
              parameters: const {
                'to': ['a@example.test'],
                'subject': 'Test',
                'body': 'Synthetic',
              },
              expiresAt: DateTime.now().add(const Duration(minutes: 5)),
              simulated: false,
              duplicateWarning: true,
              repeatAvailable: true,
              onDecision: (_) {},
              onRepeat: () => repeated = true,
            ),
          ),
        ),
      ),
    );
    expect(find.textContaining('Potential duplicate:'), findsOneWidget);
    final approve = tester.widget<FilledButton>(
      find.widgetWithText(FilledButton, 'Approve and send email'),
    );
    expect(approve.onPressed, isNull);
    await tester.ensureVisible(find.text('Confirm intentional repeat send'));
    await tester.tap(find.text('Confirm intentional repeat send'));
    expect(repeated, isTrue);
  });

  testWidgets('assistant renders a clearly labeled sample workflow', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(1440, 1000);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(_testApp());
    await tester.pumpAndSettle();

    expect(find.text('Make room for\nwhat matters.'), findsOneWidget);
    expect(find.text('Backend offline'), findsOneWidget);
    expect(find.text('Your task workspace'), findsOneWidget);
  });

  testWidgets('mobile uses bottom navigation and desktop uses sidebar', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(390, 844);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(_testApp());
    await tester.pumpAndSettle();
    expect(find.byType(NavigationBar), findsOneWidget);
    expect(find.text('WORKSPACE'), findsNothing);

    tester.view.physicalSize = const Size(1440, 900);
    await tester.pumpAndSettle();
    expect(find.byType(NavigationBar), findsNothing);
    expect(find.text('WORKSPACE'), findsOneWidget);
  });

  testWidgets('theme control changes the app theme', (tester) async {
    tester.view.physicalSize = const Size(1000, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(_testApp());
    await tester.pumpAndSettle();
    await tester.tap(find.byTooltip('Toggle theme'));
    await tester.pumpAndSettle();

    expect(find.byTooltip('Toggle theme'), findsOneWidget);
    expect(find.byIcon(Icons.light_mode_outlined), findsOneWidget);
  });

  testWidgets('primary sections navigate from the mobile shell', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(390, 844);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(_testApp());
    await tester.pumpAndSettle();

    await tester.tap(
      find.descendant(
        of: find.byType(NavigationBar),
        matching: find.text('Tasks'),
      ),
    );
    await tester.pumpAndSettle();
    expect(
      find.text('Backend is unavailable in this widget test.'),
      findsOneWidget,
    );

    await tester.tap(
      find.descendant(
        of: find.byType(NavigationBar),
        matching: find.text('Approvals'),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.text('0 requests to review'), findsOneWidget);
  });
}
