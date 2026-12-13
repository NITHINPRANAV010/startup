import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../../../core/models/task_models.dart';
import '../../../core/network/agent_workspace.dart';
import '../../../core/theme/app_tokens.dart';
import '../../../core/widgets/page_frame.dart';
import '../../../core/widgets/surface_card.dart';

class TasksPage extends ConsumerWidget {
  const TasksPage({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final asyncWorkspace = ref.watch(agentWorkspaceProvider);
    final workspace = asyncWorkspace.asData?.value;
    final tasks = workspace?.tasks ?? const <TaskSnapshot>[];
    final active = tasks
        .where(
          (task) => !{
            TaskStatus.completed,
            TaskStatus.failed,
            TaskStatus.cancelled,
            TaskStatus.rejected,
          }.contains(task.status),
        )
        .length;
    final pending = tasks
        .where((task) => task.status == TaskStatus.waitingForApproval)
        .length;
    final completed = tasks
        .where((task) => task.status == TaskStatus.completed)
        .length;
    return PageFrame(
      children: [
        const PageHeading(
          eyebrow: 'Your work',
          title: 'Tasks',
          description:
              'See what is in motion, what needs you, and what is complete.',
        ),
        const SizedBox(height: 24),
        Wrap(
          spacing: 10,
          runSpacing: 10,
          children: [
            _TaskMetric(
              value: '$active',
              label: 'In progress',
              icon: Icons.play_circle_outline,
            ),
            _TaskMetric(
              value: '$pending',
              label: 'Needs approval',
              icon: Icons.gpp_maybe_outlined,
              color: AppTokens.amber,
            ),
            _TaskMetric(
              value: '$completed',
              label: 'Completed',
              icon: Icons.task_alt_rounded,
            ),
          ],
        ),
        const SizedBox(height: 27),
        Row(
          children: [
            Expanded(
              child: Text(
                'Recent tasks',
                style: Theme.of(context).textTheme.titleMedium
                    ?.copyWith(fontWeight: FontWeight.w700),
              ),
            ),
            IconButton(
              tooltip: 'Refresh tasks',
              onPressed: () =>
                  ref.read(agentWorkspaceProvider.notifier).refresh(),
              icon: const Icon(Icons.refresh_rounded),
            ),
            if (workspace?.aiMode == 'mock') const DemoBadge(label: 'MOCK AI'),
          ],
        ),
        const SizedBox(height: 12),
        if (workspace?.message != null && tasks.isEmpty)
          SurfaceCard(child: Text(workspace!.message!))
        else if (tasks.isEmpty)
          const SurfaceCard(
            child: Text(
              'No backend tasks yet. Submit a command in Assistant to start one.',
            ),
          )
        else
          ...tasks.map(
            (task) => Padding(
              padding: const EdgeInsets.only(bottom: 9),
              child: _TaskRow(
                task: task,
                onTap: () {
                  ref.read(agentWorkspaceProvider.notifier).selectTask(task);
                  context.go('/assistant');
                },
              ),
            ),
          ),
      ],
    );
  }
}

class _TaskMetric extends StatelessWidget {
  const _TaskMetric({
    required this.value,
    required this.label,
    required this.icon,
    this.color = AppTokens.forest,
  });
  final String value;
  final String label;
  final IconData icon;
  final Color color;

  @override
  Widget build(BuildContext context) => SizedBox(
    width: 190,
    child: SurfaceCard(
      padding: const EdgeInsets.all(15),
      child: Row(
        children: [
          Icon(icon, color: color, size: 19),
          const SizedBox(width: 11),
          Text(
            value,
            style: Theme.of(context).textTheme.titleLarge
                ?.copyWith(fontWeight: FontWeight.w700),
          ),
          const SizedBox(width: 8),
          Expanded(
            child: Text(
              label,
              style: Theme.of(context).textTheme.labelSmall?.copyWith(
                color: Theme.of(context).colorScheme.onSurfaceVariant,
              ),
            ),
          ),
        ],
      ),
    ),
  );
}

class _TaskRow extends StatelessWidget {
  const _TaskRow({required this.task, required this.onTap});
  final TaskSnapshot task;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final color = switch (task.status) {
      TaskStatus.waitingForApproval ||
      TaskStatus.waitingForInput => AppTokens.amber,
      TaskStatus.failed ||
      TaskStatus.cancelled ||
      TaskStatus.rejected => AppTokens.red,
      _ => AppTokens.forest,
    };
    return SurfaceCard(
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(14),
        child: Row(
          children: [
            Container(
              width: 40,
              height: 40,
              decoration: BoxDecoration(
                color: color.withValues(alpha: .11),
                borderRadius: BorderRadius.circular(12),
              ),
              child: Icon(Icons.auto_awesome_outlined, color: color, size: 20),
            ),
            const SizedBox(width: 13),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    task.command,
                    style: Theme.of(context).textTheme.labelLarge
                        ?.copyWith(fontWeight: FontWeight.w700),
                  ),
                  const SizedBox(height: 4),
                  Text(
                    _taskSummary(task),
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
            if (MediaQuery.sizeOf(context).width > 620)
              StatusPill(label: _label(task.status), color: color)
            else
              Icon(
                Icons.chevron_right,
                color: Theme.of(context).colorScheme.onSurfaceVariant,
              ),
          ],
        ),
      ),
    );
  }
}

String _taskSummary(TaskSnapshot task) {
  final summary = task.summary ?? 'Task ${task.id}';
  if (task.inputTokens == 0 && task.outputTokens == 0) return summary;
  final cost = task.estimatedCostUsd;
  final costLabel = cost == null
      ? ''
      : ' · approx \$${cost.toStringAsFixed(6)}';
  return '$summary · Gemini ${task.inputTokens + task.outputTokens} tokens$costLabel';
}

String _label(TaskStatus status) => status.name
    .replaceAllMapped(
      RegExp(r'[A-Z]'),
      (match) => ' ${match.group(0)!.toLowerCase()}',
    )
    .replaceFirst(status.name[0], status.name[0].toUpperCase());
