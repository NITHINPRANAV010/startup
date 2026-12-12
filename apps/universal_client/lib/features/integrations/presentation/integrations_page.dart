import 'package:material_ui/material_ui.dart';

import '../../../core/theme/app_tokens.dart';
import '../../../core/widgets/execution_boundary_note.dart';
import '../../../core/widgets/page_frame.dart';
import '../../../core/widgets/surface_card.dart';

class IntegrationsPage extends StatelessWidget {
  const IntegrationsPage({super.key});

  @override
  Widget build(BuildContext context) => PageFrame(
    maxWidth: 900,
    children: [
      const PageHeading(
        eyebrow: 'Tools you can trust',
        title: 'Integrations',
        description: 'Connect services only when you are ready. Aster will request the minimum access needed.',
      ),
      const SizedBox(height: 24),
      Text(
        'Ready for the first workflow',
        style: Theme.of(context).textTheme.titleMedium
            ?.copyWith(fontWeight: FontWeight.w700),
      ),
      const SizedBox(height: 12),
      const _IntegrationCard(
        name: 'Google Calendar',
        description:
            'Plan and create events after you review each proposed change.',
        icon: Icons.calendar_month_rounded,
        status: 'Not connected',
        color: AppTokens.forest,
        primary: true,
      ),
      const SizedBox(height: 10),
      const _IntegrationCard(
        name: 'Gmail',
        description: 'Email actions are planned for a later milestone.',
        icon: Icons.mail_outline_rounded,
        status: 'Coming later',
        color: AppTokens.mutedInk,
      ),
      const SizedBox(height: 25),
      Text(
        'Designed around your permissions',
        style: Theme.of(context).textTheme.titleMedium
            ?.copyWith(fontWeight: FontWeight.w700),
      ),
      const SizedBox(height: 12),
      const SurfaceCard(
        child: Column(
          children: [
            _TrustRow(
              icon: Icons.lock_outline_rounded,
              title: 'Credentials stay on the backend',
              detail: 'The client never receives provider tokens.',
            ),
            Divider(height: 24),
            _TrustRow(
              icon: Icons.fact_check_outlined,
              title: 'Review before consequential actions',
              detail: 'The backend validates each approval before execution.',
            ),
            Divider(height: 24),
            _TrustRow(
              icon: Icons.verified_outlined,
              title: 'Results are verified',
              detail:
                  'A completed state follows confirmation from the service.',
            ),
          ],
        ),
      ),
      const SizedBox(height: 15),
      const ExecutionBoundaryNote(),
    ],
  );
}

class _IntegrationCard extends StatelessWidget {
  const _IntegrationCard({
    required this.name,
    required this.description,
    required this.icon,
    required this.status,
    required this.color,
    this.primary = false,
  });
  final String name;
  final String description;
  final IconData icon;
  final String status;
  final Color color;
  final bool primary;

  @override
  Widget build(BuildContext context) => SurfaceCard(
    padding: const EdgeInsets.all(17),
    child: Row(
      children: [
        Container(
          width: 46,
          height: 46,
          decoration: BoxDecoration(
            color: color.withValues(alpha: .11),
            borderRadius: BorderRadius.circular(14),
          ),
          child: Icon(icon, color: color),
        ),
        const SizedBox(width: 14),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Expanded(
                    child: Text(
                      name,
                      style: Theme.of(context).textTheme.titleSmall
                          ?.copyWith(fontWeight: FontWeight.w700),
                    ),
                  ),
                  StatusPill(label: status, color: color),
                ],
              ),
              const SizedBox(height: 5),
              Text(
                description,
                style: Theme.of(context).textTheme.bodySmall?.copyWith(
                  color: Theme.of(context).colorScheme.onSurfaceVariant,
                  height: 1.4,
                ),
              ),
            ],
          ),
        ),
        if (primary && MediaQuery.sizeOf(context).width > 550) ...[
          const SizedBox(width: 14),
          OutlinedButton(
            onPressed: () => showDemoNotice(
              context,
              'Google Calendar connection is not implemented yet.',
            ),
            child: const Text('Connection setup'),
          ),
        ],
      ],
    ),
  );
}

class _TrustRow extends StatelessWidget {
  const _TrustRow({
    required this.icon,
    required this.title,
    required this.detail,
  });
  final IconData icon;
  final String title;
  final String detail;

  @override
  Widget build(BuildContext context) => Row(
    crossAxisAlignment: CrossAxisAlignment.start,
    children: [
      Icon(icon, size: 20, color: Theme.of(context).colorScheme.primary),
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
              detail,
              style: Theme.of(context).textTheme.bodySmall?.copyWith(
                color: Theme.of(context).colorScheme.onSurfaceVariant,
              ),
            ),
          ],
        ),
      ),
    ],
  );
}
