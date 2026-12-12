import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import '../../../core/models/task_models.dart';
import '../../../core/theme/app_tokens.dart';
import '../../../core/widgets/surface_card.dart';
import 'agent_blocks.dart';

const _sampleSteps = [
  TaskStep(
    title: 'Understand your request',
    detail: 'Identify the people, time, and event details.',
  ),
  TaskStep(
    title: 'Choose a tool',
    detail: 'Prepare a Google Calendar event draft.',
  ),
  TaskStep(
    title: 'Ask for approval',
    detail: 'Show the exact event before taking action.',
  ),
  TaskStep(
    title: 'Create and verify',
    detail: 'Only after connection and backend approval.',
  ),
];

const _sampleEvent = CalendarEventPreview(
  title: 'Project kickoff',
  dateLabel: 'Thursday, 18 December',
  timeLabel: '10:00–10:45 AM · Asia/Kolkata',
  attendees: ['You', 'Aarav'],
  location: 'Google Meet',
);

class AssistantPage extends ConsumerStatefulWidget {
  const AssistantPage({super.key});

  @override
  ConsumerState<AssistantPage> createState() => _AssistantPageState();
}

class _AssistantPageState extends ConsumerState<AssistantPage> {
  final _controller = TextEditingController();
  String? _submittedCommand;

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  void _sendCommand() {
    final text = _controller.text.trim();
    if (text.isEmpty) return;
    setState(() => _submittedCommand = text);
    _controller.clear();
    showDemoNotice(
      context,
      'Demo only — this command was not sent to a backend.',
    );
  }

  @override
  Widget build(BuildContext context) {
    return LayoutBuilder(
      builder: (context, constraints) {
        final wide = constraints.maxWidth >= 1100;
        final content = _AssistantContent(
          controller: _controller,
          submittedCommand: _submittedCommand,
          onSend: _sendCommand,
          onDecision: (approved) => showDemoNotice(
            context,
            approved
                ? 'Demo approval recorded locally — no event was created.'
                : 'Demo request declined locally — no event was created.',
          ),
        );

        if (!wide) return content;
        return Row(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Expanded(child: content),
            SizedBox(
              width: 300,
              child: _ExecutionContextPanel(event: _sampleEvent),
            ),
          ],
        );
      },
    );
  }
}

class _AssistantContent extends StatelessWidget {
  const _AssistantContent({
    required this.controller,
    required this.onSend,
    required this.onDecision,
    this.submittedCommand,
  });

  final TextEditingController controller;
  final VoidCallback onSend;
  final ValueChanged<bool> onDecision;
  final String? submittedCommand;

  @override
  Widget build(BuildContext context) {
    final width = MediaQuery.sizeOf(context).width;
    return SingleChildScrollView(
      padding: EdgeInsets.fromLTRB(
        width < 600 ? 18 : 40,
        20,
        width < 600 ? 18 : 40,
        36,
      ),
      child: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 820),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const Eyebrow('Your personal assistant'),
              const SizedBox(height: 8),
              Text(
                'Make room for\nwhat matters.',
                style: Theme.of(context).textTheme.displaySmall?.copyWith(
                  fontWeight: FontWeight.w600,
                  letterSpacing: -2.2,
                  height: 1.03,
                ),
              ),
              const SizedBox(height: 12),
              Text(
                'Give Aster a goal. It will map the steps, keep you in control, and show what happened.',
                style: Theme.of(context).textTheme.bodyLarge?.copyWith(
                  color: Theme.of(context).colorScheme.onSurfaceVariant,
                  height: 1.55,
                ),
              ),
              const SizedBox(height: 24),
              _CommandComposer(controller: controller, onSend: onSend),
              const SizedBox(height: 12),
              Wrap(
                spacing: 8,
                runSpacing: 8,
                children: [
                  _SuggestionChip(
                    label: 'Schedule a project kickoff',
                    icon: Icons.calendar_month_outlined,
                    onTap: () => controller.text = 'Schedule a project kickoff with Aarav next Thursday at 10 AM',
                  ),
                  _SuggestionChip(
                    label: 'Summarize my day',
                    icon: Icons.auto_graph_outlined,
                    onTap: () =>
                        controller.text = 'Give me a clear summary of my day',
                  ),
                  _SuggestionChip(
                    label: 'Draft a follow-up',
                    icon: Icons.edit_note_rounded,
                    onTap: () => controller.text =
                        'Draft a follow-up email after the kickoff',
                  ),
                ],
              ),
              const SizedBox(height: 30),
              Row(
                children: [
                  Expanded(
                    child: Text(
                      'A task, from idea to outcome',
                      style: Theme.of(context).textTheme.titleMedium?.copyWith(
                        fontWeight: FontWeight.w700,
                        letterSpacing: -.3,
                      ),
                    ),
                  ),
                  const DemoBadge(label: 'SAMPLE WORKFLOW'),
                ],
              ),
              const SizedBox(height: 5),
              Text(
                'A preview of how Aster will plan and request permission before acting.',
                style: Theme.of(context).textTheme.bodySmall?.copyWith(
                  color: Theme.of(context).colorScheme.onSurfaceVariant,
                ),
              ),
              const SizedBox(height: 16),
              if (submittedCommand != null) ...[
                _SubmittedCommand(text: submittedCommand!),
                const SizedBox(height: 12),
                const RecoveryStateCard(
                  message: 'This prototype has no backend connection yet. Your command is shown only in this browser session.',
                ),
                const SizedBox(height: 12),
              ],
              const TaskPlanCard(steps: _sampleSteps),
              const SizedBox(height: 10),
              const ToolUsageChip(toolName: 'Google Calendar · create_event'),
              const SizedBox(height: 10),
              const CalendarEventPreviewCard(event: _sampleEvent),
              const SizedBox(height: 10),
              const ExecutionProgressCard(activeStep: 2),
              const SizedBox(height: 10),
              ApprovalRequestCard(onDecision: onDecision),
              const SizedBox(height: 10),
              const ExecutionResultCard(
                message: 'Once the backend and Google Calendar are connected, Aster can verify the created event and report its final details here.',
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _CommandComposer extends StatelessWidget {
  const _CommandComposer({required this.controller, required this.onSend});

  final TextEditingController controller;
  final VoidCallback onSend;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Container(
      padding: const EdgeInsets.fromLTRB(15, 11, 11, 9),
      decoration: BoxDecoration(
        color: theme.colorScheme.surface,
        borderRadius: BorderRadius.circular(20),
        border: Border.all(color: theme.dividerColor),
        boxShadow: [
          BoxShadow(
            color: Colors.black.withValues(alpha: .035),
            blurRadius: 18,
            offset: const Offset(0, 7),
          ),
        ],
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          TextField(
            controller: controller,
            minLines: 2,
            maxLines: 5,
            textCapitalization: TextCapitalization.sentences,
            onSubmitted: (_) => onSend(),
            decoration: const InputDecoration.collapsed(
              hintText: 'What would you like to get done?',
            ),
          ),
          const SizedBox(height: 10),
          Row(
            children: [
              Tooltip(
                message: 'Voice capture is not connected yet',
                child: IconButton(
                  onPressed: () => showDemoNotice(
                    context,
                    'Voice input is not connected in this prototype.',
                  ),
                  icon: const Icon(Icons.mic_none_rounded, size: 19),
                ),
              ),
              Flexible(
                child: Text(
                  'Text or voice, your choice',
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: theme.textTheme.labelSmall?.copyWith(
                    color: theme.colorScheme.onSurfaceVariant,
                  ),
                ),
              ),
              const SizedBox(width: 10),
              FilledButton.icon(
                onPressed: onSend,
                icon: const Icon(Icons.arrow_upward_rounded, size: 17),
                label: const Text('Plan task'),
              ),
            ],
          ),
        ],
      ),
    );
  }
}

class _SuggestionChip extends StatelessWidget {
  const _SuggestionChip({
    required this.label,
    required this.icon,
    required this.onTap,
  });
  final String label;
  final IconData icon;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) => ActionChip(
    onPressed: onTap,
    avatar: Icon(icon, size: 15, color: Theme.of(context).colorScheme.primary),
    label: Text(label),
    labelStyle: Theme.of(context).textTheme.labelMedium
        ?.copyWith(fontWeight: FontWeight.w600),
    backgroundColor: Theme.of(context).colorScheme.surface,
    side: BorderSide(color: Theme.of(context).dividerColor),
  );
}

class _SubmittedCommand extends StatelessWidget {
  const _SubmittedCommand({required this.text});
  final String text;

  @override
  Widget build(BuildContext context) => Align(
    alignment: Alignment.centerRight,
    child: Container(
      constraints: const BoxConstraints(maxWidth: 600),
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 13),
      decoration: BoxDecoration(
        color: AppTokens.forest.withValues(alpha: .1),
        borderRadius: BorderRadius.circular(16),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Flexible(
            child: Text(
              text,
              style: Theme.of(context).textTheme.bodyMedium
                  ?.copyWith(height: 1.45),
            ),
          ),
          const SizedBox(width: 10),
          const DemoBadge(label: 'LOCAL DEMO'),
        ],
      ),
    ),
  );
}

class _ExecutionContextPanel extends StatelessWidget {
  const _ExecutionContextPanel({required this.event});
  final CalendarEventPreview event;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Container(
      decoration: BoxDecoration(
        color: theme.colorScheme.surface,
        border: Border(left: BorderSide(color: theme.dividerColor)),
      ),
      padding: const EdgeInsets.fromLTRB(18, 24, 18, 20),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Text(
                'TASK CONTEXT',
                style: theme.textTheme.labelSmall?.copyWith(
                  letterSpacing: 1,
                  fontWeight: FontWeight.w800,
                  fontSize: 9,
                ),
              ),
              const Spacer(),
              const DemoBadge(label: 'PREVIEW'),
            ],
          ),
          const SizedBox(height: 18),
          Text(
            'Project kickoff',
            style: theme.textTheme.titleMedium?.copyWith(
              fontWeight: FontWeight.w700,
            ),
          ),
          const SizedBox(height: 5),
          Text(
            'Create a calendar event',
            style: theme.textTheme.bodySmall?.copyWith(
              color: theme.colorScheme.onSurfaceVariant,
            ),
          ),
          const SizedBox(height: 20),
          const StatusPill(label: 'Awaiting approval', color: AppTokens.amber),
          const SizedBox(height: 18),
          const Divider(),
          const SizedBox(height: 13),
          Text(
            'PROPOSED ACTION',
            style: theme.textTheme.labelSmall?.copyWith(
              letterSpacing: .8,
              fontWeight: FontWeight.w700,
              fontSize: 9,
            ),
          ),
          const SizedBox(height: 11),
          Text(
            event.title,
            style: theme.textTheme.labelLarge?.copyWith(
              fontWeight: FontWeight.w700,
            ),
          ),
          const SizedBox(height: 8),
          Text(
            '${event.dateLabel}\n${event.timeLabel}',
            style: theme.textTheme.bodySmall?.copyWith(
              color: theme.colorScheme.onSurfaceVariant,
              height: 1.5,
            ),
          ),
          const SizedBox(height: 19),
          const Divider(),
          const SizedBox(height: 14),
          const _ContextRow(
            icon: Icons.check_circle_outline,
            label: 'Request understood',
          ),
          const _ContextRow(
            icon: Icons.check_circle_outline,
            label: 'Tool selected',
          ),
          const _ContextRow(
            icon: Icons.radio_button_checked,
            label: 'Approval required',
          ),
          const _ContextRow(
            icon: Icons.circle_outlined,
            label: 'Create and verify',
          ),
          const Spacer(),
          Text(
            'Nothing runs on this screen. The backend will own approval and execution.',
            style: theme.textTheme.labelSmall?.copyWith(
              color: theme.colorScheme.onSurfaceVariant,
              height: 1.45,
            ),
          ),
        ],
      ),
    );
  }
}

class _ContextRow extends StatelessWidget {
  const _ContextRow({required this.icon, required this.label});
  final IconData icon;
  final String label;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.only(bottom: 11),
    child: Row(
      children: [
        Icon(icon, size: 16, color: AppTokens.forest),
        const SizedBox(width: 9),
        Expanded(
          child: Text(label, style: Theme.of(context).textTheme.labelSmall),
        ),
      ],
    ),
  );
}
