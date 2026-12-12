import 'package:material_ui/material_ui.dart';

import '../../../core/theme/app_tokens.dart';
import '../../../core/widgets/execution_boundary_note.dart';
import '../../../core/widgets/page_frame.dart';
import '../../../core/widgets/surface_card.dart';

class TasksPage extends StatelessWidget {
  const TasksPage({super.key});

  @override
  Widget build(BuildContext context) => PageFrame(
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
        children: const [
          _TaskMetric(
            value: '02',
            label: 'In progress',
            icon: Icons.play_circle_outline,
          ),
          _TaskMetric(
            value: '01',
            label: 'Needs approval',
            icon: Icons.gpp_maybe_outlined,
            color: AppTokens.amber,
          ),
          _TaskMetric(
            value: '08',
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
          const DemoBadge(label: 'SAMPLE DATA'),
        ],
      ),
      const SizedBox(height: 12),
      const _TaskRow(
        icon: Icons.calendar_month_outlined,
        title: 'Schedule a project kickoff',
        detail: 'Google Calendar · Proposed for Thu, 18 Dec',
        status: 'Awaiting approval',
        color: AppTokens.amber,
        time: 'Just now',
      ),
      const SizedBox(height: 9),
      const _TaskRow(
        icon: Icons.summarize_outlined,
        title: 'Prepare a morning briefing',
        detail: 'Calendar summary · Demo only',
        status: 'Completed',
        color: AppTokens.forest,
        time: 'Yesterday',
      ),
      const SizedBox(height: 9),
      const _TaskRow(
        icon: Icons.mail_outline_rounded,
        title: 'Draft a follow-up email',
        detail: 'Email draft · Not sent',
        status: 'Draft ready',
        color: AppTokens.forest,
        time: 'Yesterday',
      ),
      const SizedBox(height: 16),
      const ExecutionBoundaryNote(),
    ],
  );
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
  const _TaskRow({
    required this.icon,
    required this.title,
    required this.detail,
    required this.status,
    required this.color,
    required this.time,
  });
  final IconData icon;
  final String title;
  final String detail;
  final String status;
  final Color color;
  final String time;

  @override
  Widget build(BuildContext context) => SurfaceCard(
    padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 15),
    child: Row(
      children: [
        Container(
          width: 40,
          height: 40,
          decoration: BoxDecoration(
            color: color.withValues(alpha: .11),
            borderRadius: BorderRadius.circular(12),
          ),
          child: Icon(icon, color: color, size: 20),
        ),
        const SizedBox(width: 13),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                title,
                style: Theme.of(context).textTheme.labelLarge
                    ?.copyWith(fontWeight: FontWeight.w700),
              ),
              const SizedBox(height: 4),
              Text(
                detail,
                style: Theme.of(context).textTheme.bodySmall?.copyWith(
                  color: Theme.of(context).colorScheme.onSurfaceVariant,
                ),
              ),
            ],
          ),
        ),
        if (MediaQuery.sizeOf(context).width > 620) ...[
          StatusPill(label: status, color: color),
          const SizedBox(width: 14),
          Text(
            time,
            style: Theme.of(context).textTheme.labelSmall?.copyWith(
              color: Theme.of(context).colorScheme.onSurfaceVariant,
            ),
          ),
        ] else
          Icon(
            Icons.chevron_right,
            color: Theme.of(context).colorScheme.onSurfaceVariant,
          ),
      ],
    ),
  );
}
