import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../features/activity/presentation/activity_page.dart';
import '../features/approvals/presentation/approvals_page.dart';
import '../features/assistant/presentation/assistant_page.dart';
import '../features/integrations/presentation/integrations_page.dart';
import '../features/settings/presentation/settings_page.dart';
import '../features/shell/presentation/app_shell.dart';
import '../features/tasks/presentation/tasks_page.dart';

final routerProvider = Provider<GoRouter>((ref) {
  final router = GoRouter(
    initialLocation: '/assistant',
    routes: [
      ShellRoute(
        builder: (context, state, child) => AppShell(child: child),
        routes: [
          GoRoute(
            path: '/assistant',
            builder: (context, state) => const AssistantPage(),
          ),
          GoRoute(
            path: '/tasks',
            builder: (context, state) => const TasksPage(),
          ),
          GoRoute(
            path: '/approvals',
            builder: (context, state) => const ApprovalsPage(),
          ),
          GoRoute(
            path: '/integrations',
            builder: (context, state) => const IntegrationsPage(),
          ),
          GoRoute(
            path: '/activity',
            builder: (context, state) => const ActivityPage(),
          ),
          GoRoute(
            path: '/settings',
            builder: (context, state) => const SettingsPage(),
          ),
        ],
      ),
    ],
  );
  ref.onDispose(router.dispose);
  return router;
});
