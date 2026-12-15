import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import '../../../core/network/agent_workspace.dart';
import '../../../core/theme/app_tokens.dart';
import '../../../core/widgets/page_frame.dart';
import '../../../core/widgets/surface_card.dart';
import '../../assistant/presentation/agent_blocks.dart';

class ApprovalsPage extends ConsumerWidget {
  const ApprovalsPage({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final asyncWorkspace = ref.watch(agentWorkspaceProvider);
    final workspace = asyncWorkspace.asData?.value;
    final approvals = workspace?.approvals ?? const [];
    return PageFrame(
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
                '${approvals.length} ${approvals.length == 1 ? 'request' : 'requests'} to review',
                style: Theme.of(context).textTheme.titleSmall
                    ?.copyWith(fontWeight: FontWeight.w700),
              ),
            ),
            IconButton(
              tooltip: 'Refresh approvals',
              onPressed: () =>
                  ref.read(agentWorkspaceProvider.notifier).refresh(),
              icon: const Icon(Icons.refresh_rounded),
            ),
          ],
        ),
        const SizedBox(height: 13),
        if (workspace?.message != null && approvals.isEmpty)
          SurfaceCard(child: Text(workspace!.message!))
        else if (approvals.isEmpty)
          const SurfaceCard(
            child: Text(
              'No pending approvals. Aster will show an approval request here before a sensitive action runs.',
            ),
          )
        else
          ...approvals.map((approval) {
            final task = workspace!.tasks
                .where((item) => item.id == approval.taskId)
                .firstOrNull;
            final simulated = task?.simulated ?? false;
            return Padding(
              padding: const EdgeInsets.only(bottom: 12),
              child: ApprovalRequestCard(
                action: approval.action,
                parameters: approval.parameters,
                expiresAt: approval.expiresAt,
                simulated: simulated,
                contextLabel: 'Task ${approval.taskId}',
                busy: workspace.refreshing,
                duplicateWarning: workspace.duplicateApprovalId == approval.id,
                repeatAvailable: workspace.repeatConfirmationAvailable,
                onRepeat: () => ref
                    .read(agentWorkspaceProvider.notifier)
                    .decide(approval, approve: true, confirmRepeat: true),
                onDecision: (approve) => ref
                    .read(agentWorkspaceProvider.notifier)
                    .decide(approval, approve: approve),
              ),
            );
          }),
      ],
    );
  }
}
