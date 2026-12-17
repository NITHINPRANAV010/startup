import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:universal_agentic_ai/features/assistant/presentation/agent_blocks.dart';

void main() {
  testWidgets('Notepad approval shows exact text and hides internal target IDs', (
    tester,
  ) async {
    const exactText =
        'Aster is your personal AI assistant. It plans tasks and verifies results.';
    await tester.pumpWidget(
      MaterialApp(
        theme: ThemeData(useMaterial3: true),
        home: Scaffold(
          body: ApprovalRequestCard(
            action: 'computer_prepare_notepad_text',
            parameters: const {
              'application': 'notepad',
              'target_id': 'private-target-id-that-must-not-be-rendered',
              'document_id': 'private-document-id-must-not-be-rendered',
              'window_title': 'Untitled - Notepad',
              'text': exactText,
            },
            expiresAt: DateTime.utc(2026, 12, 17, 10, 15),
            simulated: false,
            onDecision: _noDecision,
          ),
        ),
      ),
    );

    expect(find.text('Prepare an unsaved Notepad draft'), findsOneWidget);
    expect(find.text('Approve and type into Notepad'), findsOneWidget);
    expect(find.text(exactText), findsOneWidget);
    expect(find.textContaining('Aster opened for this task'), findsOneWidget);
    expect(find.textContaining('UNSAVED · NO FILE CHANGES'), findsOneWidget);
    expect(find.textContaining('private-target-id'), findsNothing);
    expect(find.textContaining('private-document-id'), findsNothing);
  });
}

void _noDecision(bool _) {}
