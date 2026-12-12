import 'package:material_ui/material_ui.dart';

import '../theme/app_tokens.dart';
import 'surface_card.dart';

class ExecutionBoundaryNote extends StatelessWidget {
  const ExecutionBoundaryNote({super.key});

  @override
  Widget build(BuildContext context) => SurfaceCard(
    padding: const EdgeInsets.all(14),
    child: Row(
      children: [
        const Icon(Icons.info_outline, color: AppTokens.amber, size: 18),
        const SizedBox(width: 9),
        Expanded(
          child: Text(
            'These are sample interface details. No external service has been contacted and no action has run.',
            style: Theme.of(context).textTheme.bodySmall?.copyWith(
              color: Theme.of(context).colorScheme.onSurfaceVariant,
              height: 1.4,
            ),
          ),
        ),
      ],
    ),
  );
}
