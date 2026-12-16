import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../../core/models/task_models.dart';
import '../../../core/network/agent_workspace.dart';
import '../../../core/theme/app_tokens.dart';
import '../../../core/widgets/surface_card.dart';
import 'agent_blocks.dart';
import 'browser_workspace_panel.dart';

class AssistantPage extends ConsumerStatefulWidget {
  const AssistantPage({super.key});

  @override
  ConsumerState<AssistantPage> createState() => _AssistantPageState();
}

class _AssistantPageState extends ConsumerState<AssistantPage> {
  final _controller = TextEditingController();

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  void _sendCommand() {
    final command = _controller.text.trim();
    if (command.isEmpty) return;
    _controller.clear();
    ref.read(agentWorkspaceProvider.notifier).submitCommand(command);
  }

  @override
  Widget build(BuildContext context) {
    final asyncWorkspace = ref.watch(agentWorkspaceProvider);
    final workspace = asyncWorkspace.asData?.value;
    final task = workspace?.currentTask;
    return LayoutBuilder(
      builder: (context, constraints) {
        final browserTask =
            task != null &&
            (task.browserActive ||
                task.selectedTools.contains('controlled_browser_research') ||
                task.selectedTools.contains('public_browser_research') ||
                (workspace?.events.any(
                      (event) =>
                          event.taskId == task.id &&
                          event.type.startsWith('browser.'),
                    ) ??
                    false));
        final wide = constraints.maxWidth >= 1100 && task != null;
        final content = _AssistantContent(
          controller: _controller,
          workspace: workspace,
          task: task,
          onSend: _sendCommand,
          onRefresh: () => ref.read(agentWorkspaceProvider.notifier).refresh(),
          onApprove: task?.approval == null
              ? null
              : () => ref
                    .read(agentWorkspaceProvider.notifier)
                    .decide(
                      ApprovalInboxItem(
                        id: task!.approval!.id,
                        taskId: task.id,
                        action: task.approval!.action,
                        parameters: task.approval!.parameters,
                        expiresAt: task.approval!.expiresAt,
                        status: task.approval!.status,
                      ),
                      approve: true,
                    ),
          onReject: task?.approval == null
              ? null
              : () => ref
                    .read(agentWorkspaceProvider.notifier)
                    .decide(
                      ApprovalInboxItem(
                        id: task!.approval!.id,
                        taskId: task.id,
                        action: task.approval!.action,
                        parameters: task.approval!.parameters,
                        expiresAt: task.approval!.expiresAt,
                        status: task.approval!.status,
                      ),
                      approve: false,
                    ),
          inlineBrowserWorkspace: !wide,
        );
        if (!wide) return content;
        return Row(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Expanded(flex: browserTask ? 6 : 1, child: content),
            if (browserTask)
              Expanded(
                flex: 5,
                child: BrowserWorkspacePanel(
                  task: task,
                  events: workspace?.events ?? const [],
                  images: workspace?.browserImages ?? const {},
                  privateFrame: workspace?.browserPrivateFrame,
                  savedSessions: workspace?.browserSavedSessions ?? const [],
                  onPause: () => ref
                      .read(agentWorkspaceProvider.notifier)
                      .controlBrowser(task.id, pause: true),
                  onResume: (saveSession) => ref
                      .read(agentWorkspaceProvider.notifier)
                      .controlBrowser(
                        task.id,
                        pause: false,
                        saveSession: saveSession,
                      ),
                  onTakeControl: () => ref
                      .read(agentWorkspaceProvider.notifier)
                      .takeBrowserControl(task.id),
                  onPrivateInput: (input) => ref
                      .read(agentWorkspaceProvider.notifier)
                      .sendBrowserInput(task.id, input),
                  onUseSavedSession: (sessionId) => ref
                      .read(agentWorkspaceProvider.notifier)
                      .useBrowserSavedSession(task.id, sessionId),
                  onDeleteSavedSession: (sessionId) => ref
                      .read(agentWorkspaceProvider.notifier)
                      .deleteBrowserSavedSession(sessionId),
                  onStop: () =>
                      ref.read(agentWorkspaceProvider.notifier).cancel(task.id),
                ),
              )
            else
              SizedBox(width: 300, child: _ExecutionContextPanel(task: task)),
          ],
        );
      },
    );
  }
}

class _AssistantContent extends StatelessWidget {
  const _AssistantContent({
    required this.controller,
    required this.workspace,
    required this.task,
    required this.onSend,
    required this.onRefresh,
    required this.onApprove,
    required this.onReject,
    required this.inlineBrowserWorkspace,
  });

  final TextEditingController controller;
  final AgentWorkspaceState? workspace;
  final TaskSnapshot? task;
  final VoidCallback onSend;
  final VoidCallback onRefresh;
  final VoidCallback? onApprove;
  final VoidCallback? onReject;
  final bool inlineBrowserWorkspace;

  @override
  Widget build(BuildContext context) {
    final width = MediaQuery.sizeOf(context).width;
    final theme = Theme.of(context);
    final enabled =
        workspace?.backendOnline == true &&
        workspace?.authReady == true &&
        workspace?.aiMode != 'unavailable' &&
        workspace?.submitting != true;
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
                style: theme.textTheme.displaySmall?.copyWith(
                  fontWeight: FontWeight.w600,
                  letterSpacing: -2.2,
                  height: 1.03,
                ),
              ),
              const SizedBox(height: 12),
              Text(
                'Give Aster a goal. It will plan the steps, request approval, and report what the backend actually did.',
                style: theme.textTheme.bodyLarge?.copyWith(
                  color: theme.colorScheme.onSurfaceVariant,
                  height: 1.55,
                ),
              ),
              const SizedBox(height: 16),
              _ConnectionStatus(workspace: workspace, onRefresh: onRefresh),
              const SizedBox(height: 16),
              _CommandComposer(
                controller: controller,
                onSend: onSend,
                enabled: enabled,
                submitting: workspace?.submitting == true,
              ),
              if (!enabled) ...[
                const SizedBox(height: 9),
                Row(
                  children: [
                    Expanded(
                      child: Text(
                        workspace?.message ??
                            'Connect to the backend to plan a task.',
                        style: theme.textTheme.bodySmall?.copyWith(
                          color: theme.colorScheme.onSurfaceVariant,
                        ),
                      ),
                    ),
                    TextButton(
                      onPressed: () => context.go('/settings'),
                      child: const Text('Open settings'),
                    ),
                  ],
                ),
              ],
              if (workspace?.message != null && enabled) ...[
                const SizedBox(height: 9),
                _InlineMessage(message: workspace!.message!),
              ],
              const SizedBox(height: 12),
              Wrap(
                spacing: 8,
                runSpacing: 8,
                children: [
                  _SuggestionChip(
                    label: 'Find a free time tomorrow evening',
                    icon: Icons.calendar_month_outlined,
                    onTap: () => controller.text = 'Check my calendar, find a free time tomorrow evening and schedule a meeting.',
                  ),
                  _SuggestionChip(
                    label: 'Draft a follow-up email',
                    icon: Icons.edit_note_rounded,
                    onTap: () => controller.text =
                        'Draft a follow-up email to the kickoff attendees.',
                  ),
                ],
              ),
              const SizedBox(height: 30),
              Row(
                children: [
                  Expanded(
                    child: Text(
                      task == null ? 'Your task workspace' : 'Task workflow',
                      style: theme.textTheme.titleMedium?.copyWith(
                        fontWeight: FontWeight.w700,
                        letterSpacing: -.3,
                      ),
                    ),
                  ),
                  if (task?.simulated == true)
                    const DemoBadge(label: 'SIMULATED BACKEND'),
                ],
              ),
              const SizedBox(height: 6),
              Text(
                task == null
                    ? 'Plans and task history appear here after you submit a command.'
                    : 'Task state and progress are loaded from the authoritative backend.',
                style: theme.textTheme.bodySmall?.copyWith(
                  color: theme.colorScheme.onSurfaceVariant,
                ),
              ),
              const SizedBox(height: 14),
              if (task == null)
                const _EmptyTaskState()
              else
                _TaskWorkflow(
                  task: task!,
                  approvalBusy: workspace?.refreshing == true,
                  onApprove: onApprove,
                  onReject: onReject,
                  inlineBrowserWorkspace: inlineBrowserWorkspace,
                ),
            ],
          ),
        ),
      ),
    );
  }
}

class _ConnectionStatus extends StatelessWidget {
  const _ConnectionStatus({required this.workspace, required this.onRefresh});
  final AgentWorkspaceState? workspace;
  final VoidCallback onRefresh;

  @override
  Widget build(BuildContext context) {
    final online = workspace?.backendOnline == true;
    final authenticated = workspace?.authReady == true;
    final modelAvailable = workspace?.aiMode != 'unavailable';
    final color = online && authenticated && modelAvailable
        ? AppTokens.forest
        : AppTokens.amber;
    final text = workspace == null
        ? 'Connecting to Aster backend…'
        : !online
        ? 'Backend offline'
        : !authenticated
        ? 'Backend online · sign in required'
        : !modelAvailable
        ? 'Backend online · Gemini API key is missing'
        : 'Backend connected · ${workspace!.aiMode == 'mock' ? 'Demo AI' : 'Gemini AI'}';
    return Row(
      children: [
        Icon(
          online && authenticated
              ? Icons.cloud_done_outlined
              : Icons.cloud_off_outlined,
          size: 17,
          color: color,
        ),
        const SizedBox(width: 7),
        Expanded(
          child: Text(
            text,
            style: Theme.of(context).textTheme.labelMedium
                ?.copyWith(color: color),
          ),
        ),
        IconButton(
          tooltip: 'Refresh backend status',
          visualDensity: VisualDensity.compact,
          onPressed: onRefresh,
          icon: const Icon(Icons.refresh_rounded, size: 18),
        ),
      ],
    );
  }
}

class _CommandComposer extends StatelessWidget {
  const _CommandComposer({
    required this.controller,
    required this.onSend,
    required this.enabled,
    required this.submitting,
  });

  final TextEditingController controller;
  final VoidCallback onSend;
  final bool enabled;
  final bool submitting;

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
            enabled: enabled,
            minLines: 2,
            maxLines: 5,
            textCapitalization: TextCapitalization.sentences,
            onSubmitted: (_) => enabled ? onSend() : null,
            decoration: InputDecoration.collapsed(
              hintText: enabled
                  ? 'What would you like to get done?'
                  : 'Connect and sign in to plan a task',
            ),
          ),
          const SizedBox(height: 10),
          Row(
            children: [
              Tooltip(
                message: 'Voice capture is not connected yet',
                child: IconButton(
                  onPressed: null,
                  icon: const Icon(Icons.mic_none_rounded, size: 19),
                ),
              ),
              Expanded(
                child: Text(
                  submitting
                      ? 'Planning securely on the backend…'
                      : 'Your command is sent to the Aster backend',
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: theme.textTheme.labelSmall?.copyWith(
                    color: theme.colorScheme.onSurfaceVariant,
                  ),
                ),
              ),
              const SizedBox(width: 10),
              FilledButton.icon(
                onPressed: enabled ? onSend : null,
                icon: Icon(
                  submitting
                      ? Icons.hourglass_top_rounded
                      : Icons.arrow_upward_rounded,
                  size: 17,
                ),
                label: Text(submitting ? 'Planning…' : 'Plan task'),
              ),
            ],
          ),
        ],
      ),
    );
  }
}

class _TaskWorkflow extends ConsumerWidget {
  const _TaskWorkflow({
    required this.task,
    required this.approvalBusy,
    required this.onApprove,
    required this.onReject,
    required this.inlineBrowserWorkspace,
  });

  final TaskSnapshot task;
  final bool approvalBusy;
  final VoidCallback? onApprove;
  final VoidCallback? onReject;
  final bool inlineBrowserWorkspace;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final browserEvents =
        (ref.watch(agentWorkspaceProvider).asData?.value.events ?? const [])
            .where(
              (event) =>
                  event.taskId == task.id && event.type.startsWith('browser.'),
            )
            .toList();
    final workspace = ref.watch(agentWorkspaceProvider).asData?.value;
    final browserTask =
        task.browserActive ||
        task.selectedTools.contains('controlled_browser_research') ||
        task.selectedTools.contains('public_browser_research') ||
        browserEvents.isNotEmpty;
    final event = task.approval?.action == 'calendar_create_event'
        ? CalendarEventPreview.fromAction(task.approval!.parameters)
        : null;
    return Column(
      children: [
        SurfaceCard(
          padding: const EdgeInsets.all(16),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Expanded(
                    child: Text(
                      task.command,
                      style: Theme.of(context).textTheme.titleSmall
                          ?.copyWith(fontWeight: FontWeight.w700),
                    ),
                  ),
                  StatusPill(
                    label: _statusLabel(task.status),
                    color: _statusColor(task.status),
                  ),
                ],
              ),
              if (task.summary != null) ...[
                const SizedBox(height: 10),
                Text(
                  task.summary!,
                  style: Theme.of(context).textTheme.bodySmall?.copyWith(
                    color: Theme.of(context).colorScheme.onSurfaceVariant,
                    height: 1.5,
                  ),
                ),
              ],
              const SizedBox(height: 12),
              if (task.steps.isNotEmpty)
                TaskPlanCard(steps: task.steps, simulated: task.simulated),
              if (task.selectedTools.isNotEmpty) ...[
                const SizedBox(height: 10),
                ToolUsageChip(
                  toolName: task.selectedTools.join(' → '),
                  simulated: task.simulated,
                ),
              ],
              if ({
                TaskStatus.created,
                TaskStatus.planning,
                TaskStatus.waitingForInput,
                TaskStatus.waitingForApproval,
                TaskStatus.executing,
                TaskStatus.verifying,
              }.contains(task.status)) ...[
                const SizedBox(height: 10),
                ExecutionProgressCard(
                  status: task.status,
                  simulated: task.simulated,
                ),
              ],
              if (event != null) ...[
                const SizedBox(height: 10),
                CalendarEventPreviewCard(
                  event: event,
                  simulated: task.simulated,
                ),
              ],
              if (browserTask && inlineBrowserWorkspace)
                BrowserWorkspacePanel(
                  task: task,
                  events: workspace?.events ?? const [],
                  images: workspace?.browserImages ?? const {},
                  privateFrame: workspace?.browserPrivateFrame,
                  savedSessions: workspace?.browserSavedSessions ?? const [],
                  compact: true,
                  onPause: () => ref
                      .read(agentWorkspaceProvider.notifier)
                      .controlBrowser(task.id, pause: true),
                  onResume: (saveSession) => ref
                      .read(agentWorkspaceProvider.notifier)
                      .controlBrowser(
                        task.id,
                        pause: false,
                        saveSession: saveSession,
                      ),
                  onTakeControl: () => ref
                      .read(agentWorkspaceProvider.notifier)
                      .takeBrowserControl(task.id),
                  onPrivateInput: (input) => ref
                      .read(agentWorkspaceProvider.notifier)
                      .sendBrowserInput(task.id, input),
                  onUseSavedSession: (sessionId) => ref
                      .read(agentWorkspaceProvider.notifier)
                      .useBrowserSavedSession(task.id, sessionId),
                  onDeleteSavedSession: (sessionId) => ref
                      .read(agentWorkspaceProvider.notifier)
                      .deleteBrowserSavedSession(sessionId),
                  onStop: () =>
                      ref.read(agentWorkspaceProvider.notifier).cancel(task.id),
                ),
              if (task.status == TaskStatus.waitingForApproval &&
                  task.approval != null) ...[
                const SizedBox(height: 10),
                ApprovalRequestCard(
                  action: task.approval!.action,
                  parameters: task.approval!.parameters,
                  contextLabel: 'This task is awaiting your review.',
                  expiresAt: task.approval!.expiresAt,
                  simulated: task.simulated,
                  busy: approvalBusy,
                  duplicateWarning:
                      ref
                          .watch(agentWorkspaceProvider)
                          .asData
                          ?.value
                          .duplicateApprovalId ==
                      task.approval!.id,
                  repeatAvailable:
                      ref
                          .watch(agentWorkspaceProvider)
                          .asData
                          ?.value
                          .repeatConfirmationAvailable ==
                      true,
                  onRepeat: () => ref
                      .read(agentWorkspaceProvider.notifier)
                      .decide(
                        ApprovalInboxItem(
                          id: task.approval!.id,
                          taskId: task.id,
                          action: task.approval!.action,
                          parameters: task.approval!.parameters,
                          expiresAt: task.approval!.expiresAt,
                          status: task.approval!.status,
                        ),
                        approve: true,
                        confirmRepeat: true,
                      ),
                  onDecision: (approve) =>
                      approve ? onApprove?.call() : onReject?.call(),
                ),
              ],
              if (task.result != null) ...[
                const SizedBox(height: 10),
                ExecutionResultCard(
                  message: _resultMessage(task.result!),
                  verified: task.result!['verified'] == true,
                  simulated: task.simulated,
                ),
                if (task.result!['approval_changes'] is List)
                  _ApprovalChangesCard(
                    changes: (task.result!['approval_changes'] as List)
                        .whereType<Map>()
                        .map(
                          (change) => change.map(
                            (key, value) => MapEntry(key.toString(), value),
                          ),
                        )
                        .toList(growable: false),
                  ),
                if (task.result!['controlled_test_site'] == true)
                  Padding(
                    padding: const EdgeInsets.only(top: 8),
                    child: Text(
                      'Source: ${task.result!['source_title']} · ${task.result!['source_path']}\n${task.result!['source_text']}',
                      style: Theme.of(context).textTheme.bodySmall,
                    ),
                  ),
                if (task.result!['public_site'] == true)
                  _PublicBrowserSource(result: task.result!),
              ],
              if (task.errorCode != null) ...[
                const SizedBox(height: 10),
                RecoveryStateCard(
                  message: task.errorCode == 'gmail_send_outcome_unknown'
                      ? 'Gmail did not confirm whether the message was sent. Check the send status before considering another attempt. Aster will never resend it automatically.'
                      : task.errorCode == 'tool_permission_required'
                      ? 'This action needs a permission or integration that is not enabled for your account. No action was run.'
                      : task.errorCode == 'execution_outcome_unknown'
                      ? 'The Calendar result could not be confirmed. Check Google Calendar and task activity before retrying.'
                      : task.errorCode == 'calendar_slot_unavailable'
                      ? 'That Calendar slot is no longer free. No event was created; request a new time.'
                      : task.errorCode == 'calendar_integration_failed'
                      ? 'Google Calendar could not be checked. Review your connection and permissions, then retry.'
                      : task.errorCode == 'movie_booking_outcome_unknown'
                      ? 'Aster may have confirmed this simulated booking, but could not verify the saved result. Check its persisted status before doing anything else. Aster will not repeat checkout.'
                      : task.errorCode == 'movie_duplicate_action_blocked'
                      ? 'A matching movie booking was already prepared or completed for these seats. Aster blocked the duplicate.'
                      : task.errorCode == 'movie_booking_budget_exceeded'
                      ? 'The selected seats exceed your stated total budget. No booking was prepared; ask Aster to find another option.'
                      : task.errorCode == 'movie_booking_seats_not_adjacent'
                      ? 'The selected seats were not adjacent. No booking was prepared; ask Aster to choose another option.'
                      : task.errorCode == 'browser_interrupted'
                      ? 'The backend restarted and closed this browser session. Aster did not replay the task. Review its activity, then start a new task if you still want to continue.'
                      : 'Task stopped (${task.errorCode}). Review its activity and refresh backend state before trying again.',
                ),
                if (task.errorCode == 'gmail_send_outcome_unknown')
                  Align(
                    alignment: Alignment.centerLeft,
                    child: TextButton.icon(
                      onPressed: approvalBusy
                          ? null
                          : () => ref
                                .read(agentWorkspaceProvider.notifier)
                                .reconcileGmailSend(task.id),
                      icon: const Icon(Icons.sync_rounded, size: 17),
                      label: const Text('Check Gmail send status'),
                    ),
                  ),
                if (task.errorCode == 'movie_booking_outcome_unknown')
                  Align(
                    alignment: Alignment.centerLeft,
                    child: TextButton.icon(
                      onPressed: approvalBusy
                          ? null
                          : () => ref
                                .read(agentWorkspaceProvider.notifier)
                                .reconcileMovieBooking(task.id),
                      icon: const Icon(Icons.sync_rounded, size: 17),
                      label: const Text('Check saved booking status'),
                    ),
                  ),
              ],
              if (!browserTask &&
                  !{
                    'completed',
                    'failed',
                    'cancelled',
                    'rejected',
                    'outcome_unknown',
                  }.contains(_statusName(task.status))) ...[
                const SizedBox(height: 8),
                Align(
                  alignment: Alignment.centerRight,
                  child: TextButton.icon(
                    onPressed: () => ref
                        .read(agentWorkspaceProvider.notifier)
                        .cancel(task.id),
                    icon: const Icon(Icons.cancel_outlined, size: 17),
                    label: const Text('Cancel task'),
                  ),
                ),
              ],
            ],
          ),
        ),
      ],
    );
  }
}

class _PublicBrowserSource extends StatelessWidget {
  const _PublicBrowserSource({required this.result});

  final Map<String, Object?> result;

  @override
  Widget build(BuildContext context) {
    final source =
        result['sourceUrl'] as String? ?? result['source_url'] as String?;
    final title =
        result['sourceTitle'] as String? ?? result['source_title'] as String?;
    final evidence =
        result['sourceEvidence'] as String? ??
        result['source_evidence'] as String?;
    final uri = source == null ? null : Uri.tryParse(source);
    final allowed =
        uri != null &&
        uri.scheme == 'https' &&
        uri.host == 'docs.python.org' &&
        uri.pathSegments.isNotEmpty &&
        {
          '3.11',
          '3.12',
          '3.13',
          '3.14',
          '3.15',
        }.contains(uri.pathSegments.first);
    return Padding(
      padding: const EdgeInsets.only(top: 8),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          if (title != null) Text('Source · $title'),
          if (allowed)
            TextButton.icon(
              onPressed: () => launchUrl(uri),
              icon: const Icon(Icons.open_in_new_rounded, size: 16),
              label: const Text('Open verified source'),
            ),
          if (evidence != null)
            SelectableText(
              '“$evidence”',
              style: Theme.of(context).textTheme.bodySmall,
            ),
        ],
      ),
    );
  }
}

String _resultMessage(Map<String, Object?> result) {
  final output = result['output'];
  final note = output is Map ? output['note'] as String? : null;
  final booking = output is Map ? output['booking_details'] : null;
  final confirmation = output is Map ? output['confirmation'] : null;
  if (result['tool'] == 'movie_booking_confirm' && booking is Map) {
    final code = confirmation is Map ? confirmation['booking_code'] : null;
    return 'Simulated booking confirmed${code is String ? ' · $code' : ''}: '
        '${booking['movie_name']} at ${booking['theatre_name']}, '
        '${booking['show_date_label']} ${booking['showtime']}, '
        'seats ${(booking['seats'] as List<Object?>? ?? const []).join(', ')} · '
        '₹${booking['total_price']}. No payment was taken.';
  }
  return result['message'] as String? ?? note ?? 'Task result received.';
}

class _ApprovalChangesCard extends StatelessWidget {
  const _ApprovalChangesCard({required this.changes});

  final List<Map> changes;

  @override
  Widget build(BuildContext context) => Card(
    child: Padding(
      padding: const EdgeInsets.all(14),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            'Booking details changed · review again',
            style: Theme.of(context).textTheme.titleSmall,
          ),
          const SizedBox(height: 6),
          for (final change in changes)
            Padding(
              padding: const EdgeInsets.only(top: 4),
              child: Text(
                '${_changeLabel(change['field']?.toString())}: '
                '${_changeValue(change['approved'])} → '
                '${_changeValue(change['current'])}',
              ),
            ),
        ],
      ),
    ),
  );

  static String _changeLabel(String? field) => switch (field) {
    'unit_price' => 'Price per ticket',
    'total_price' => 'Total price',
    'show_date_label' => 'Date',
    'showtime' => 'Showtime',
    'movie_name' => 'Movie',
    'theatre_name' => 'Theatre',
    'seats' => 'Seats',
    _ => field ?? 'Booking detail',
  };

  static String _changeValue(Object? value) {
    if (value is num) return '₹${value.toString()}';
    if (value is List) return value.join(', ');
    return value?.toString() ?? 'Unknown';
  }
}

class _ExecutionContextPanel extends StatelessWidget {
  const _ExecutionContextPanel({required this.task});
  final TaskSnapshot task;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final event = task.approval?.action == 'calendar_create_event'
        ? CalendarEventPreview.fromAction(task.approval!.parameters)
        : null;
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
              if (task.simulated) const DemoBadge(label: 'SIMULATED'),
            ],
          ),
          const SizedBox(height: 18),
          Text(
            _statusLabel(task.status),
            style: theme.textTheme.titleMedium?.copyWith(
              fontWeight: FontWeight.w700,
            ),
          ),
          const SizedBox(height: 6),
          Text(
            task.command,
            maxLines: 4,
            overflow: TextOverflow.ellipsis,
            style: theme.textTheme.bodySmall?.copyWith(
              color: theme.colorScheme.onSurfaceVariant,
            ),
          ),
          if (event != null) ...[
            const SizedBox(height: 20),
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
            Text(event.title, style: theme.textTheme.labelLarge),
            const SizedBox(height: 7),
            Text(
              '${event.dateLabel}\n${event.timeLabel}',
              style: theme.textTheme.bodySmall?.copyWith(height: 1.5),
            ),
          ],
          const Spacer(),
          Text(
            task.simulated
                ? 'This backend task uses simulated integrations; no external service was changed.'
                : 'The backend owns approval and execution. This panel displays its task state.',
            style: theme.textTheme.labelSmall?.copyWith(height: 1.45),
          ),
        ],
      ),
    );
  }
}

class _ConnectionMessage extends StatelessWidget {
  const _ConnectionMessage({required this.message});
  final String message;

  @override
  Widget build(BuildContext context) => SurfaceCard(
    child: Row(
      children: [
        const Icon(Icons.info_outline_rounded, color: AppTokens.amber),
        const SizedBox(width: 10),
        Expanded(child: Text(message)),
      ],
    ),
  );
}

class _EmptyTaskState extends StatelessWidget {
  const _EmptyTaskState();

  @override
  Widget build(BuildContext context) => const SurfaceCard(
    child: Row(
      children: [
        Icon(Icons.route_outlined),
        SizedBox(width: 11),
        Expanded(
          child: Text(
            'Your submitted task plan and backend events will appear here.',
          ),
        ),
      ],
    ),
  );
}

class _InlineMessage extends StatelessWidget {
  const _InlineMessage({required this.message});
  final String message;

  @override
  Widget build(BuildContext context) => _ConnectionMessage(message: message);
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

String _statusName(TaskStatus status) => status.name.replaceAllMapped(
  RegExp(r'[A-Z]'),
  (match) => '_${match.group(0)!.toLowerCase()}',
);

String _statusLabel(TaskStatus status) => switch (status) {
  TaskStatus.created => 'Created',
  TaskStatus.planning => 'Planning',
  TaskStatus.waitingForInput => 'Needs details',
  TaskStatus.waitingForApproval => 'Waiting for approval',
  TaskStatus.executing => 'Executing',
  TaskStatus.verifying => 'Verifying',
  TaskStatus.verificationPending => 'Verification pending',
  TaskStatus.outcomeUnknown => 'Outcome unknown',
  TaskStatus.completed => 'Completed',
  TaskStatus.failed => 'Failed',
  TaskStatus.cancelled => 'Cancelled',
  TaskStatus.rejected => 'Rejected',
  TaskStatus.unknown => 'Unknown state',
};

Color _statusColor(TaskStatus status) => switch (status) {
  TaskStatus.waitingForApproval ||
  TaskStatus.waitingForInput => AppTokens.amber,
  TaskStatus.failed ||
  TaskStatus.cancelled ||
  TaskStatus.rejected => AppTokens.red,
  TaskStatus.completed => AppTokens.forest,
  _ => AppTokens.forest,
};
