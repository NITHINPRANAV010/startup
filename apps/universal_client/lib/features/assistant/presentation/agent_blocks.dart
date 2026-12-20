import 'package:material_ui/material_ui.dart';

import '../../../core/models/task_models.dart';
import '../../../core/theme/app_tokens.dart';
import '../../../core/widgets/surface_card.dart';

String taskErrorMessage(String code) => switch (code) {
  'gmail_send_outcome_unknown' => 'Gmail did not confirm whether the message was sent. Check the send status before considering another attempt. Aster will never resend it automatically.',
  'tool_permission_required' => 'This action needs a permission or integration that is not enabled for your account. No action was run.',
  'execution_outcome_unknown' => 'The Calendar result could not be confirmed. Check Google Calendar and task activity before retrying.',
  'calendar_slot_unavailable' => 'That Calendar slot is no longer free. No event was created; request a new time.',
  'calendar_integration_failed' => 'Google Calendar could not be checked. Review your connection and permissions, then retry.',
  'movie_booking_outcome_unknown' => 'Aster may have confirmed this simulated booking, but could not verify the saved result. Check its persisted status before doing anything else. Aster will not repeat checkout.',
  'movie_duplicate_action_blocked' => 'A matching movie booking was already prepared or completed for these seats. Aster blocked the duplicate.',
  'movie_booking_budget_exceeded' => 'The selected seats exceed your stated total budget. No booking was prepared; ask Aster to find another option.',
  'movie_booking_seats_not_adjacent' => 'The selected seats were not adjacent. No booking was prepared; ask Aster to choose another option.',
  'browser_interrupted' => 'The backend restarted and closed this browser session. Aster did not replay the task. Review its activity, then start a new task if you still want to continue.',
  'computer_use_notepad_activation_failed' => 'Windows could not launch Notepad through its registered app identity. No text was entered. Check that Notepad is installed, then reconnect Windows Computer Use and retry.',
  'computer_use_notepad_launch_failed' => 'Windows could not launch a new Notepad window. No text was entered. Check Notepad and reconnect Windows Computer Use before retrying.',
  'computer_use_new_notepad_window_unavailable' => 'Windows did not expose one unique new Notepad window for this task. No text was entered. Existing Notepad windows were left untouched. Check whether a new unsaved draft appeared before retrying.',
  'computer_use_new_notepad_window_ambiguous' => 'More than one new Notepad window appeared during activation. Aster stopped without selecting one or entering text. In Integrations, choose the exact blank single-tab window you want Aster to use, then submit the task again.',
  'computer_use_outcome_unknown' => 'Aster could not confirm whether the text finished entering. Inspect the new unsaved Notepad document before doing anything else. Aster will not repeat the input.',
  'computer_use_emergency_stopped' => 'Windows control stopped. Aster did not start another computer action. Reconnect only if you want to continue.',
  'computer_use_session_expired_or_cancelled' ||
  'computer_use_stopped_before_input' => 'The Windows control permission expired or was cancelled before typing. No text was entered.',
  'computer_use_target_changed' || 'computer_use_document_changed' => 'The Notepad window or selected document changed after review. Aster stopped without typing. Start a new task if you still want to prepare text.',
  'computer_use_target_not_focused' => 'Aster could not confirm the exact Notepad window was focused. No text was entered.',
  'computer_use_notepad_not_blank' => 'The Aster-opened Notepad document is no longer blank. Aster left its contents unchanged.',
  'computer_use_administrator_not_allowed' => 'For safety, Windows Computer Use must run as a normal user. Restart FastAPI without Administrator privileges.',
  _ =>
    'Task stopped ($code). Review its activity and refresh backend state before trying again.',
};

class TaskPlanCard extends StatelessWidget {
  const TaskPlanCard({required this.steps, this.simulated = false, super.key});

  final List<TaskStep> steps;
  final bool simulated;

  @override
  Widget build(BuildContext context) => SurfaceCard(
    padding: const EdgeInsets.all(16),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        _BlockHeading(
          icon: Icons.route_outlined,
          title: 'Plan',
          trailing: simulated
              ? const DemoBadge(label: 'SIMULATED')
              : const DemoBadge(label: 'BACKEND PLAN'),
        ),
        const SizedBox(height: 13),
        ...List.generate(
          steps.length,
          (index) => Padding(
            padding: EdgeInsets.only(
              bottom: index == steps.length - 1 ? 0 : 12,
            ),
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Container(
                  width: 22,
                  height: 22,
                  alignment: Alignment.center,
                  decoration: BoxDecoration(
                    color: AppTokens.mint,
                    borderRadius: BorderRadius.circular(7),
                  ),
                  child: Text(
                    '${index + 1}',
                    style: const TextStyle(
                      fontSize: 11,
                      color: AppTokens.forest,
                      fontWeight: FontWeight.w800,
                    ),
                  ),
                ),
                const SizedBox(width: 10),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        steps[index].title,
                        style: Theme.of(context).textTheme.labelLarge
                            ?.copyWith(fontWeight: FontWeight.w700),
                      ),
                      const SizedBox(height: 2),
                      Text(
                        steps[index].detail,
                        style: Theme.of(context).textTheme.bodySmall?.copyWith(
                          color: Theme.of(context).colorScheme.onSurfaceVariant,
                          height: 1.4,
                        ),
                      ),
                    ],
                  ),
                ),
              ],
            ),
          ),
        ),
      ],
    ),
  );
}

class ExecutionProgressCard extends StatelessWidget {
  const ExecutionProgressCard({
    required this.status,
    required this.simulated,
    super.key,
  });

  final TaskStatus status;
  final bool simulated;

  int get _stage => switch (status) {
    TaskStatus.created ||
    TaskStatus.planning ||
    TaskStatus.waitingForInput => 1,
    TaskStatus.waitingForApproval => 3,
    TaskStatus.executing || TaskStatus.verifying => 4,
    TaskStatus.completed => 4,
    _ => 1,
  };

  String get _statusLabel => switch (status) {
    TaskStatus.created => 'Task created',
    TaskStatus.planning => 'Planning on the backend',
    TaskStatus.waitingForInput => 'Waiting for more details',
    TaskStatus.waitingForApproval => 'Waiting for your approval',
    TaskStatus.executing => 'Approved action is executing',
    TaskStatus.verifying => 'Verifying the backend result',
    TaskStatus.completed => 'Backend task completed',
    _ => 'Task status updated',
  };

  @override
  Widget build(BuildContext context) => SurfaceCard(
    padding: const EdgeInsets.all(16),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        _BlockHeading(
          icon: Icons.linear_scale_rounded,
          title: 'Execution progress',
          trailing: DemoBadge(label: simulated ? 'SIMULATED' : 'BACKEND STATE'),
        ),
        const SizedBox(height: 16),
        Row(
          children: List.generate(
            4,
            (index) => Expanded(
              child: Container(
                height: 4,
                margin: EdgeInsets.only(right: index == 3 ? 0 : 5),
                decoration: BoxDecoration(
                  color: index < _stage
                      ? AppTokens.forest
                      : AppTokens.surfaceSoft,
                  borderRadius: BorderRadius.circular(9),
                ),
              ),
            ),
          ),
        ),
        const SizedBox(height: 12),
        Row(
          children: [
            const Icon(
              Icons.radio_button_checked,
              color: AppTokens.forest,
              size: 15,
            ),
            const SizedBox(width: 7),
            Expanded(
              child: Text(
                _statusLabel,
                style: Theme.of(context).textTheme.labelMedium
                    ?.copyWith(fontWeight: FontWeight.w700),
              ),
            ),
            Text(
              'Stage $_stage of 4',
              style: Theme.of(context).textTheme.labelSmall?.copyWith(
                color: Theme.of(context).colorScheme.onSurfaceVariant,
              ),
            ),
          ],
        ),
      ],
    ),
  );
}

class ToolUsageChip extends StatelessWidget {
  const ToolUsageChip({
    required this.toolName,
    this.simulated = true,
    super.key,
  });

  final String toolName;
  final bool simulated;

  @override
  Widget build(BuildContext context) => SurfaceCard(
    padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
    child: Row(
      children: [
        Container(
          width: 29,
          height: 29,
          decoration: BoxDecoration(
            color: AppTokens.mint,
            borderRadius: BorderRadius.circular(9),
          ),
          child: const Icon(
            Icons.calendar_month_outlined,
            size: 16,
            color: AppTokens.forest,
          ),
        ),
        const SizedBox(width: 10),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                toolName,
                style: Theme.of(context).textTheme.labelMedium
                    ?.copyWith(fontWeight: FontWeight.w700),
              ),
              Text(
                simulated
                    ? 'Registered tool · simulated adapter'
                    : 'Registered backend tool',
                style: Theme.of(context).textTheme.labelSmall?.copyWith(
                  color: Theme.of(context).colorScheme.onSurfaceVariant,
                ),
              ),
            ],
          ),
        ),
        DemoBadge(label: simulated ? 'SIMULATED' : 'SELECTED'),
      ],
    ),
  );
}

class CalendarEventPreviewCard extends StatelessWidget {
  const CalendarEventPreviewCard({
    required this.event,
    this.simulated = true,
    super.key,
  });

  final CalendarEventPreview event;
  final bool simulated;

  @override
  Widget build(BuildContext context) => SurfaceCard(
    padding: const EdgeInsets.all(16),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        _BlockHeading(
          icon: Icons.event_available_outlined,
          title: 'Event preview',
          trailing: DemoBadge(label: simulated ? 'SIMULATED' : 'PROPOSED'),
        ),
        const SizedBox(height: 12),
        Text(
          event.title,
          style: Theme.of(context).textTheme.titleSmall
              ?.copyWith(fontWeight: FontWeight.w700),
        ),
        const SizedBox(height: 8),
        _DetailLine(
          icon: Icons.calendar_today_outlined,
          label: event.dateLabel,
        ),
        const SizedBox(height: 5),
        _DetailLine(icon: Icons.schedule_outlined, label: event.timeLabel),
        if (event.location != null) ...[
          const SizedBox(height: 5),
          _DetailLine(icon: Icons.location_on_outlined, label: event.location!),
        ],
        const SizedBox(height: 10),
        Wrap(
          spacing: 6,
          runSpacing: 6,
          children: event.attendees
              .map(
                (attendee) => Chip(
                  visualDensity: VisualDensity.compact,
                  label: Text(attendee),
                  avatar: const Icon(Icons.person_outline, size: 14),
                ),
              )
              .toList(growable: false),
        ),
      ],
    ),
  );
}

class ApprovalRequestCard extends StatelessWidget {
  const ApprovalRequestCard({
    required this.action,
    required this.parameters,
    required this.expiresAt,
    required this.simulated,
    required this.onDecision,
    this.contextLabel,
    this.busy = false,
    this.duplicateWarning = false,
    this.repeatAvailable = false,
    this.onRepeat,
    super.key,
  });

  final String action;
  final Map<String, Object?> parameters;
  final DateTime expiresAt;
  final bool simulated;
  final ValueChanged<bool> onDecision;
  final String? contextLabel;
  final bool busy;
  final bool duplicateWarning;
  final bool repeatAvailable;
  final VoidCallback? onRepeat;

  @override
  Widget build(BuildContext context) => SurfaceCard(
    padding: const EdgeInsets.all(16),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: [
            const Icon(
              Icons.gpp_maybe_outlined,
              color: AppTokens.amber,
              size: 20,
            ),
            const SizedBox(width: 8),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    _approvalTitle(action),
                    style: Theme.of(context).textTheme.titleSmall
                        ?.copyWith(fontWeight: FontWeight.w700),
                  ),
                  if (contextLabel != null)
                    Text(
                      contextLabel!,
                      style: Theme.of(context).textTheme.bodySmall,
                    ),
                ],
              ),
            ),
            DemoBadge(
              label: simulated
                  ? 'SIMULATED'
                  : action == 'gmail_send_email'
                  ? 'REAL GMAIL'
                  : action.startsWith('computer_')
                  ? 'WINDOWS UIA'
                  : 'BACKEND ACTION',
            ),
            const SizedBox(width: 7),
            const StatusPill(label: 'Pending', color: AppTokens.amber),
          ],
        ),
        const SizedBox(height: 10),
        if (!simulated && action == 'calendar_create_event')
          Text(
            'Calendar: your connected primary Google Calendar',
            style: Theme.of(context).textTheme.bodySmall,
          ),
        if (action == 'gmail_send_email')
          _EmailApprovalDetails(parameters: parameters)
        else if (action == 'movie_booking_confirm')
          _MovieBookingApprovalDetails(parameters: parameters)
        else if (action == 'computer_prepare_notepad_text')
          _ComputerUseApprovalDetails(parameters: parameters)
        else
          ...parameters.entries.map(
            (entry) => Padding(
              padding: const EdgeInsets.only(bottom: 4),
              child: Text(
                '${entry.key.replaceAll('_', ' ')}: ${entry.value}',
                style: Theme.of(context).textTheme.bodySmall,
              ),
            ),
          ),
        if (duplicateWarning) ...[
          const SizedBox(height: 10),
          Text(
            repeatAvailable
                ? 'Potential duplicate: a matching email was already verified as sent. Review the message above before choosing to send it again.'
                : 'Potential duplicate: the earlier send is still unresolved. Check its status before taking further action.',
            style: Theme.of(context).textTheme.bodySmall
                ?.copyWith(color: AppTokens.amber),
          ),
        ],
        const SizedBox(height: 5),
        Text(
          '$action · expires ${expiresAt.toLocal()}',
          style: Theme.of(context).textTheme.labelSmall
              ?.copyWith(color: Theme.of(context).colorScheme.onSurfaceVariant),
        ),
        const SizedBox(height: 9),
        Text(
          action.startsWith('computer_')
              ? 'This approval applies only to the new Notepad window and exact text shown above. Aster will not save the document. If the window or document changes, the action stops safely.'
              : 'The backend binds approval to these details. A changed or expired action requires a new review.',
          style: Theme.of(context).textTheme.bodySmall?.copyWith(
            color: Theme.of(context).colorScheme.onSurfaceVariant,
            height: 1.4,
          ),
        ),
        const SizedBox(height: 14),
        Wrap(
          spacing: 8,
          runSpacing: 8,
          children: [
            FilledButton.icon(
              onPressed: busy || duplicateWarning
                  ? null
                  : () => onDecision(true),
              icon: const Icon(Icons.check, size: 17),
              label: Text(
                simulated
                    ? 'Approve simulated action'
                    : action == 'gmail_send_email'
                    ? 'Approve and send email'
                    : action == 'computer_prepare_notepad_text'
                    ? 'Approve and type into Notepad'
                    : 'Approve action',
              ),
            ),
            if (duplicateWarning && repeatAvailable)
              OutlinedButton(
                onPressed: busy ? null : onRepeat,
                child: const Text('Confirm intentional repeat send'),
              ),
            OutlinedButton(
              onPressed: busy ? null : () => onDecision(false),
              child: const Text('Reject'),
            ),
          ],
        ),
      ],
    ),
  );
}

String _approvalTitle(String action) => switch (action) {
  'movie_booking_confirm' => 'Simulated movie booking',
  'computer_prepare_notepad_text' => 'Prepare an unsaved Notepad draft',
  'computer_open_notepad' => 'Open Notepad',
  'computer_observe_notepad' => 'Inspect Notepad',
  _ => action.replaceAll('_', ' '),
};

class _ComputerUseApprovalDetails extends StatelessWidget {
  const _ComputerUseApprovalDetails({required this.parameters});

  final Map<String, Object?> parameters;

  @override
  Widget build(BuildContext context) {
    final title = parameters['window_title'] as String? ?? 'Notepad';
    final text = parameters['text'] as String? ?? '';
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text('Target window', style: Theme.of(context).textTheme.labelMedium),
        const SizedBox(height: 3),
        Text('The new Notepad window Aster opened for this task · $title'),
        const SizedBox(height: 10),
        Text(
          'Exact text to enter',
          style: Theme.of(context).textTheme.labelMedium,
        ),
        const SizedBox(height: 5),
        Container(
          width: double.infinity,
          constraints: const BoxConstraints(maxHeight: 240),
          padding: const EdgeInsets.all(11),
          decoration: BoxDecoration(
            color: Theme.of(context).colorScheme.surfaceContainerHighest,
            borderRadius: BorderRadius.circular(10),
          ),
          child: SingleChildScrollView(
            child: SelectableText(
              text,
              style: Theme.of(context).textTheme.bodySmall,
            ),
          ),
        ),
        const SizedBox(height: 8),
        const StatusPill(
          label: 'UNSAVED · NO FILE CHANGES',
          color: AppTokens.forest,
        ),
      ],
    );
  }
}

class _MovieBookingApprovalDetails extends StatelessWidget {
  const _MovieBookingApprovalDetails({required this.parameters});

  final Map<String, Object?> parameters;

  @override
  Widget build(BuildContext context) {
    final seats = (parameters['seats'] as List<Object?>? ?? const [])
        .whereType<String>()
        .join(', ');
    final currency = parameters['currency'] == 'INR' ? '₹' : '';
    final details = <(String, String)>[
      ('Movie', parameters['movie_name'] as String? ?? 'Movie'),
      ('Theatre', parameters['theatre_name'] as String? ?? 'Theatre'),
      (
        'Show',
        '${parameters['show_date_label'] ?? parameters['show_date'] ?? ''} · ${parameters['showtime'] ?? ''}',
      ),
      ('Seats', seats),
      (
        'Tickets',
        '${parameters['ticket_count'] ?? ''} · $currency${parameters['unit_price'] ?? ''} each',
      ),
      ('Total', '$currency${parameters['total_price'] ?? ''}'),
      (
        'Action',
        parameters['exact_action'] as String? ??
            'Complete this synthetic booking.',
      ),
    ];
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        for (final item in details)
          Padding(
            padding: const EdgeInsets.only(bottom: 6),
            child: RichText(
              text: TextSpan(
                style: Theme.of(context).textTheme.bodySmall,
                children: [
                  TextSpan(
                    text: '${item.$1}: ',
                    style: const TextStyle(fontWeight: FontWeight.w700),
                  ),
                  TextSpan(text: item.$2),
                ],
              ),
            ),
          ),
        const SizedBox(height: 4),
        const StatusPill(
          label: 'SIMULATION · NO PAYMENT',
          color: AppTokens.forest,
        ),
      ],
    );
  }
}

class _EmailApprovalDetails extends StatelessWidget {
  const _EmailApprovalDetails({required this.parameters});

  final Map<String, Object?> parameters;

  @override
  Widget build(BuildContext context) {
    final to = (parameters['to'] as List<Object?>? ?? const [])
        .whereType<String>();
    final cc = (parameters['cc'] as List<Object?>? ?? const [])
        .whereType<String>();
    final bcc = (parameters['bcc'] as List<Object?>? ?? const [])
        .whereType<String>();
    final attachments =
        (parameters['attachments'] as List<Object?>? ?? const [])
            .whereType<String>();
    final body = parameters['body'] as String? ?? '';
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        _emailField(
          context,
          'To',
          to.isEmpty ? 'Missing recipient' : to.join(', '),
        ),
        if (cc.isNotEmpty) _emailField(context, 'Cc', cc.join(', ')),
        if (bcc.isNotEmpty) _emailField(context, 'Bcc', bcc.join(', ')),
        _emailField(context, 'Subject', parameters['subject'] as String? ?? ''),
        const SizedBox(height: 5),
        Text('Message body', style: Theme.of(context).textTheme.labelMedium),
        const SizedBox(height: 5),
        Container(
          width: double.infinity,
          constraints: const BoxConstraints(maxHeight: 280),
          padding: const EdgeInsets.all(11),
          decoration: BoxDecoration(
            color: Theme.of(context).colorScheme.surfaceContainerHighest,
            borderRadius: BorderRadius.circular(10),
          ),
          child: SingleChildScrollView(
            child: SelectableText(
              body,
              style: Theme.of(context).textTheme.bodySmall,
            ),
          ),
        ),
        const SizedBox(height: 7),
        _emailField(
          context,
          'Attachments',
          attachments.isEmpty ? 'None' : attachments.join(', '),
        ),
      ],
    );
  }

  Widget _emailField(BuildContext context, String label, String value) =>
      Padding(
        padding: const EdgeInsets.only(bottom: 5),
        child: RichText(
          text: TextSpan(
            style: Theme.of(context).textTheme.bodySmall,
            children: [
              TextSpan(
                text: '$label: ',
                style: const TextStyle(fontWeight: FontWeight.w700),
              ),
              TextSpan(text: value),
            ],
          ),
        ),
      );
}

class ExecutionResultCard extends StatelessWidget {
  const ExecutionResultCard({
    required this.message,
    required this.verified,
    required this.simulated,
    super.key,
  });

  final String message;
  final bool verified;
  final bool simulated;

  @override
  Widget build(BuildContext context) => SurfaceCard(
    child: Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Icon(
          verified ? Icons.task_alt_rounded : Icons.info_outline_rounded,
          color: verified ? AppTokens.forest : AppTokens.amber,
        ),
        const SizedBox(width: 11),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Expanded(
                    child: Text(
                      verified ? 'Result verified by backend' : 'Task result',
                      style: const TextStyle(fontWeight: FontWeight.w700),
                    ),
                  ),
                  DemoBadge(label: simulated ? 'SIMULATED' : 'BACKEND'),
                ],
              ),
              const SizedBox(height: 4),
              Text(
                message,
                style: Theme.of(context).textTheme.bodySmall?.copyWith(
                  color: Theme.of(context).colorScheme.onSurfaceVariant,
                  height: 1.45,
                ),
              ),
            ],
          ),
        ),
      ],
    ),
  );
}

class RecoveryStateCard extends StatelessWidget {
  const RecoveryStateCard({required this.message, super.key});

  final String message;

  @override
  Widget build(BuildContext context) => SurfaceCard(
    child: Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const Icon(Icons.error_outline_rounded, color: AppTokens.red),
        const SizedBox(width: 10),
        Expanded(
          child: Text(
            message,
            style: Theme.of(context).textTheme.bodySmall?.copyWith(height: 1.5),
          ),
        ),
      ],
    ),
  );
}

class _BlockHeading extends StatelessWidget {
  const _BlockHeading({required this.icon, required this.title, this.trailing});

  final IconData icon;
  final String title;
  final Widget? trailing;

  @override
  Widget build(BuildContext context) => Row(
    children: [
      Icon(icon, size: 18, color: Theme.of(context).colorScheme.primary),
      const SizedBox(width: 8),
      Expanded(
        child: Text(
          title,
          style: Theme.of(context).textTheme.labelLarge
              ?.copyWith(fontWeight: FontWeight.w700),
        ),
      ),
      ?trailing,
    ],
  );
}

class _DetailLine extends StatelessWidget {
  const _DetailLine({required this.icon, required this.label});
  final IconData icon;
  final String label;

  @override
  Widget build(BuildContext context) => Row(
    children: [
      Icon(
        icon,
        size: 15,
        color: Theme.of(context).colorScheme.onSurfaceVariant,
      ),
      const SizedBox(width: 8),
      Expanded(
        child: Text(label, style: Theme.of(context).textTheme.bodySmall),
      ),
    ],
  );
}
