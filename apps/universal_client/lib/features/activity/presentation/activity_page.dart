import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../../../core/models/task_models.dart';
import '../../../core/network/agent_workspace.dart';
import '../../../core/theme/app_tokens.dart';
import '../../../core/widgets/page_frame.dart';
import '../../../core/widgets/surface_card.dart';

class ActivityPage extends ConsumerWidget {
  const ActivityPage({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final workspace = ref.watch(agentWorkspaceProvider).asData?.value;
    final events = workspace?.events ?? const <TaskEventEnvelope>[];
    return PageFrame(
      maxWidth: 900,
      children: [
        const PageHeading(
          eyebrow: 'A clear record',
          title: 'Activity',
          description: 'Review backend task events and see which outcomes were verified.',
        ),
        const SizedBox(height: 22),
        Row(
          children: [
            Expanded(
              child: Text(
                'Recent activity',
                style: Theme.of(context).textTheme.titleMedium
                    ?.copyWith(fontWeight: FontWeight.w700),
              ),
            ),
            IconButton(
              tooltip: 'Refresh activity',
              onPressed: () =>
                  ref.read(agentWorkspaceProvider.notifier).refresh(),
              icon: const Icon(Icons.refresh_rounded),
            ),
            if (workspace?.aiMode == 'mock')
              const DemoBadge(label: 'SIMULATED TOOLS'),
          ],
        ),
        const SizedBox(height: 13),
        if (workspace?.message != null && events.isEmpty)
          SurfaceCard(child: Text(workspace!.message!))
        else if (events.isEmpty)
          const SurfaceCard(
            child: Text(
              'Backend task events will appear here after you submit a command.',
            ),
          )
        else
          ...events.map((event) {
            final task = workspace!.tasks
                .where((item) => item.id == event.taskId)
                .firstOrNull;
            final descriptor = _describe(event, task);
            final simulated =
                event.data['simulated'] == true || task?.simulated == true;
            return Padding(
              padding: const EdgeInsets.only(bottom: 8),
              child: _ActivityRow(
                event: event,
                title: descriptor.$1,
                description: descriptor.$2,
                color: descriptor.$3,
                simulated: simulated,
                onTap: task == null
                    ? null
                    : () {
                        ref
                            .read(agentWorkspaceProvider.notifier)
                            .selectTask(task);
                        context.go('/assistant');
                      },
              ),
            );
          }),
      ],
    );
  }
}

class _ActivityRow extends StatelessWidget {
  const _ActivityRow({
    required this.event,
    required this.title,
    required this.description,
    required this.color,
    required this.simulated,
    required this.onTap,
  });

  final TaskEventEnvelope event;
  final String title;
  final String description;
  final Color color;
  final bool simulated;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) => SurfaceCard(
    padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 13),
    child: InkWell(
      onTap: onTap,
      borderRadius: BorderRadius.circular(13),
      child: Row(
        children: [
          Container(
            width: 36,
            height: 36,
            decoration: BoxDecoration(
              color: color.withValues(alpha: .11),
              borderRadius: BorderRadius.circular(11),
            ),
            child: Icon(_eventIcon(event.type), color: color, size: 18),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    Expanded(
                      child: Text(
                        title,
                        style: Theme.of(context).textTheme.labelLarge
                            ?.copyWith(fontWeight: FontWeight.w700),
                      ),
                    ),
                    if (simulated) const DemoBadge(label: 'SIMULATED'),
                  ],
                ),
                const SizedBox(height: 3),
                Text(
                  description,
                  style: Theme.of(context).textTheme.bodySmall?.copyWith(
                    color: Theme.of(context).colorScheme.onSurfaceVariant,
                  ),
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                ),
              ],
            ),
          ),
          const SizedBox(width: 10),
          Text(
            _relativeTime(event.occurredAt),
            style: Theme.of(context).textTheme.labelSmall?.copyWith(
              color: Theme.of(context).colorScheme.onSurfaceVariant,
            ),
          ),
        ],
      ),
    ),
  );
}

(String, String, Color) _describe(TaskEventEnvelope event, TaskSnapshot? task) {
  final command = task?.command ?? 'Task ${event.taskId}';
  return switch (event.type) {
    'task.created' => ('Command received', command, AppTokens.mutedInk),
    'task.planning' => ('Planning started', command, AppTokens.forest),
    'tool.started' => (
      'Tool selected',
      '${event.data['tool'] ?? 'Registered tool'} · $command',
      AppTokens.forest,
    ),
    'tool.completed' => (
      'Tool completed',
      '${event.data['tool'] ?? 'Registered tool'} returned a result.',
      AppTokens.forest,
    ),
    'browser.page_observed' => (
      'Controlled browser visited',
      '${event.data['title'] ?? 'Page'} · ${event.data['path'] ?? '/'}',
      AppTokens.forest,
    ),
    'approval.required' => (
      'Approval requested',
      '${event.data['action'] ?? 'Sensitive action'} is waiting for your decision.',
      AppTokens.amber,
    ),
    'approval.rejected' || 'task.rejected' => (
      'Action rejected',
      'No action was executed.',
      AppTokens.amber,
    ),
    'approval.expired' => (
      'Approval expired',
      'The action was not executed.',
      AppTokens.amber,
    ),
    'task.waiting_for_input' => (
      'More detail needed',
      '${event.data['message'] ?? 'Aster needs more information.'}',
      AppTokens.amber,
    ),
    'task.executing' => (
      'Execution started',
      '${event.data['tool'] ?? 'Approved tool'} is running on the backend.',
      AppTokens.forest,
    ),
    'task.verifying' => (
      'Verifying result',
      'The backend is checking the tool result.',
      AppTokens.forest,
    ),
    'task.completed' => (
      'Task completed',
      event.data['verified'] == true
          ? 'Backend verified the result.'
          : 'Task finished.',
      AppTokens.forest,
    ),
    'task.cancelled' => (
      'Task cancelled',
      'Backend confirmed cancellation.',
      AppTokens.mutedInk,
    ),
    'task.failed' => (
      'Task stopped safely',
      '${event.data['code'] ?? 'Execution failed'}',
      AppTokens.red,
    ),
    _ => (event.type, command, AppTokens.mutedInk),
  };
}

IconData _eventIcon(String type) => switch (type) {
  'approval.required' => Icons.gpp_maybe_outlined,
  'task.completed' => Icons.task_alt_rounded,
  'task.failed' => Icons.error_outline_rounded,
  'tool.started' || 'tool.completed' => Icons.build_outlined,
  _ => Icons.timeline_outlined,
};

String _relativeTime(DateTime value) {
  final delta = DateTime.now().difference(value.toLocal());
  if (delta.inMinutes < 1) return 'Now';
  if (delta.inHours < 1) return '${delta.inMinutes}m';
  if (delta.inDays < 1) return '${delta.inHours}h';
  return '${delta.inDays}d';
}
