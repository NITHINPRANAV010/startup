import 'package:material_ui/material_ui.dart';

import '../../../core/models/task_models.dart';
import '../../../core/theme/app_tokens.dart';
import '../../../core/widgets/execution_boundary_note.dart';
import '../../../core/widgets/page_frame.dart';
import '../../../core/widgets/surface_card.dart';
import '../../assistant/presentation/agent_blocks.dart';

const _approvalEvent = CalendarEventPreview(
  title: 'Project kickoff',
  dateLabel: 'Thursday, 18 December',
  timeLabel: '10:00–10:45 AM · Asia/Kolkata',
  attendees: ['You', 'Aarav'],
  location: 'Google Meet',
);

class ApprovalsPage extends StatelessWidget {
  const ApprovalsPage({super.key});

  @override
  Widget build(BuildContext context) => PageFrame(
    maxWidth: 850,
    children: [
      const PageHeading(
        eyebrow: 'You are in control',
        title: 'Approvals',
        description: 'Review the exact action and its details before anything can happen.',
      ),
      const SizedBox(height: 22),
      Row(
        children: [
          const Icon(
            Icons.pending_actions_rounded,
            size: 19,
            color: AppTokens.amber,
          ),
          const SizedBox(width: 8),
          Expanded(
            child: Text(
              '1 request to review',
              style: Theme.of(context).textTheme.titleSmall
                  ?.copyWith(fontWeight: FontWeight.w700),
            ),
          ),
          const DemoBadge(label: 'SAMPLE REQUEST'),
        ],
      ),
      const SizedBox(height: 13),
      SurfaceCard(
        padding: const EdgeInsets.all(18),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                const Icon(
                  Icons.calendar_month_rounded,
                  color: AppTokens.forest,
                ),
                const SizedBox(width: 10),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        'Create a calendar event',
                        style: Theme.of(context).textTheme.titleSmall
                            ?.copyWith(fontWeight: FontWeight.w700),
                      ),
                      Text(
                        'Requested from your command · Demo only',
                        style: Theme.of(context).textTheme.bodySmall?.copyWith(
                          color: Theme.of(context).colorScheme.onSurfaceVariant,
                        ),
                      ),
                    ],
                  ),
                ),
                const StatusPill(label: 'Pending', color: AppTokens.amber),
              ],
            ),
            const SizedBox(height: 18),
            const CalendarEventPreviewCard(event: _approvalEvent),
            const SizedBox(height: 14),
            const _PermissionSummary(),
            const SizedBox(height: 15),
            Wrap(
              spacing: 9,
              runSpacing: 8,
              children: [
                FilledButton.icon(
                  onPressed: () => showDemoNotice(
                    context,
                    'Demo approval only — no Calendar event was created.',
                  ),
                  icon: const Icon(Icons.check_rounded),
                  label: const Text('Approve demo request'),
                ),
                OutlinedButton(
                  onPressed: () => showDemoNotice(
                    context,
                    'Demo request dismissed locally.',
                  ),
                  child: const Text('Decline'),
                ),
              ],
            ),
          ],
        ),
      ),
      const SizedBox(height: 12),
      const ExecutionBoundaryNote(),
    ],
  );
}

class _PermissionSummary extends StatelessWidget {
  const _PermissionSummary();

  @override
  Widget build(BuildContext context) => Container(
    padding: const EdgeInsets.all(13),
    decoration: BoxDecoration(
      color: Theme.of(context).scaffoldBackgroundColor,
      borderRadius: BorderRadius.circular(12),
    ),
    child: Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Icon(
          Icons.policy_outlined,
          size: 18,
          color: Theme.of(context).colorScheme.primary,
        ),
        const SizedBox(width: 10),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                'What approval means',
                style: Theme.of(context).textTheme.labelLarge
                    ?.copyWith(fontWeight: FontWeight.w700),
              ),
              const SizedBox(height: 4),
              Text(
                'Approval will be bound to this exact event, your account, and its expiry. A changed event requires a new review.',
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
