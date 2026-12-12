import 'package:material_ui/material_ui.dart';

import '../../../core/models/task_models.dart';
import '../../../core/theme/app_tokens.dart';
import '../../../core/widgets/surface_card.dart';

class TaskPlanCard extends StatelessWidget {
  const TaskPlanCard({required this.steps, super.key});

  final List<TaskStep> steps;

  @override
  Widget build(BuildContext context) => SurfaceCard(
    padding: const EdgeInsets.all(16),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const _BlockHeading(
          icon: Icons.route_outlined,
          title: 'Plan',
          trailing: DemoBadge(label: 'SAMPLE PLAN'),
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
  const ExecutionProgressCard({required this.activeStep, super.key});

  final int activeStep;

  @override
  Widget build(BuildContext context) => SurfaceCard(
    padding: const EdgeInsets.all(16),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const _BlockHeading(
          icon: Icons.linear_scale_rounded,
          title: 'Execution progress',
          trailing: DemoBadge(label: 'SIMULATED'),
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
                  color: index < activeStep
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
                'Waiting for your approval',
                style: Theme.of(context).textTheme.labelMedium
                    ?.copyWith(fontWeight: FontWeight.w700),
              ),
            ),
            Text(
              'Step 3 of 4',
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
  const ToolUsageChip({required this.toolName, super.key});

  final String toolName;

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
                'Selected tool · not connected',
                style: Theme.of(context).textTheme.labelSmall?.copyWith(
                  color: Theme.of(context).colorScheme.onSurfaceVariant,
                ),
              ),
            ],
          ),
        ),
        const DemoBadge(label: 'PREVIEW'),
      ],
    ),
  );
}

class CalendarEventPreviewCard extends StatelessWidget {
  const CalendarEventPreviewCard({required this.event, super.key});

  final CalendarEventPreview event;

  @override
  Widget build(BuildContext context) => SurfaceCard(
    padding: const EdgeInsets.all(16),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const _BlockHeading(
          icon: Icons.event_available_outlined,
          title: 'Event preview',
          trailing: DemoBadge(label: 'NOT CREATED'),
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
  const ApprovalRequestCard({required this.onDecision, super.key});

  final ValueChanged<bool> onDecision;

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
              child: Text(
                'Your approval is needed',
                style: Theme.of(context).textTheme.titleSmall
                    ?.copyWith(fontWeight: FontWeight.w700),
              ),
            ),
            const DemoBadge(label: 'DEMO ONLY'),
          ],
        ),
        const SizedBox(height: 8),
        Text(
          'Aster would ask before adding this event. This preview is not connected to Google Calendar.',
          style: Theme.of(context).textTheme.bodySmall?.copyWith(
            color: Theme.of(context).colorScheme.onSurfaceVariant,
            height: 1.45,
          ),
        ),
        const SizedBox(height: 14),
        Wrap(
          spacing: 8,
          runSpacing: 8,
          children: [
            FilledButton.icon(
              onPressed: () => onDecision(true),
              icon: const Icon(Icons.check, size: 17),
              label: const Text('Approve demo'),
            ),
            OutlinedButton(
              onPressed: () => onDecision(false),
              child: const Text('Decline demo'),
            ),
          ],
        ),
      ],
    ),
  );
}

class ExecutionResultCard extends StatelessWidget {
  const ExecutionResultCard({required this.message, super.key});

  final String message;

  @override
  Widget build(BuildContext context) => SurfaceCard(
    child: Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const Icon(Icons.info_outline_rounded, color: AppTokens.amber),
        const SizedBox(width: 11),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const Text(
                'No external action was performed',
                style: TextStyle(fontWeight: FontWeight.w700),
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
        const Icon(Icons.wifi_off_rounded, color: AppTokens.red),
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
