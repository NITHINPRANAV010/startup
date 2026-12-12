import 'package:material_ui/material_ui.dart';

import '../../../core/theme/app_tokens.dart';
import '../../../core/widgets/page_frame.dart';
import '../../../core/widgets/surface_card.dart';

class ActivityPage extends StatelessWidget {
  const ActivityPage({super.key});

  @override
  Widget build(BuildContext context) => PageFrame(
    maxWidth: 900,
    children: [
      const PageHeading(
        eyebrow: 'A clear record',
        title: 'Activity',
        description:
            'Review task updates and know which outcomes were verified.',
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
          const DemoBadge(label: 'SAMPLE HISTORY'),
        ],
      ),
      const SizedBox(height: 13),
      const _ActivityRow(
        icon: Icons.gpp_maybe_outlined,
        title: 'Approval requested',
        description: 'Project kickoff · Google Calendar',
        time: 'Just now',
        color: AppTokens.amber,
      ),
      const _ActivityRow(
        icon: Icons.build_outlined,
        title: 'Tool selected',
        description: 'calendar.create_event · Demo preview',
        time: '1 min ago',
        color: AppTokens.forest,
      ),
      const _ActivityRow(
        icon: Icons.route_outlined,
        title: 'Plan prepared',
        description: '4 steps · Awaiting approval',
        time: '1 min ago',
        color: AppTokens.forest,
      ),
      const _ActivityRow(
        icon: Icons.chat_bubble_outline_rounded,
        title: 'Command received',
        description: 'Schedule a project kickoff with Aarav',
        time: '2 min ago',
        color: AppTokens.mutedInk,
      ),
      const SizedBox(height: 12),
      const SurfaceCard(
        padding: EdgeInsets.all(14),
        child: Text(
          'Sample history is local interface content. Verified results will only appear after a connected backend confirms them.',
          style: TextStyle(height: 1.45),
        ),
      ),
    ],
  );
}

class _ActivityRow extends StatelessWidget {
  const _ActivityRow({
    required this.icon,
    required this.title,
    required this.description,
    required this.time,
    required this.color,
  });
  final IconData icon;
  final String title;
  final String description;
  final String time;
  final Color color;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.only(bottom: 9),
    child: SurfaceCard(
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
      child: Row(
        children: [
          Container(
            width: 36,
            height: 36,
            decoration: BoxDecoration(
              color: color.withValues(alpha: .11),
              borderRadius: BorderRadius.circular(11),
            ),
            child: Icon(icon, size: 18, color: color),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  title,
                  style: Theme.of(context).textTheme.labelLarge
                      ?.copyWith(fontWeight: FontWeight.w700),
                ),
                const SizedBox(height: 3),
                Text(
                  description,
                  style: Theme.of(context).textTheme.bodySmall?.copyWith(
                    color: Theme.of(context).colorScheme.onSurfaceVariant,
                  ),
                ),
              ],
            ),
          ),
          Text(
            time,
            style: Theme.of(context).textTheme.labelSmall?.copyWith(
              color: Theme.of(context).colorScheme.onSurfaceVariant,
            ),
          ),
        ],
      ),
    ),
  );
}
