import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../../../core/providers/app_providers.dart';
import '../../../core/theme/app_tokens.dart';
import '../../../core/widgets/surface_card.dart';

class _Destination {
  const _Destination(this.label, this.path, this.icon, this.selectedIcon);

  final String label;
  final String path;
  final IconData icon;
  final IconData selectedIcon;
}

const _destinations = [
  _Destination(
    'Assistant',
    '/assistant',
    Icons.auto_awesome_outlined,
    Icons.auto_awesome,
  ),
  _Destination(
    'Tasks',
    '/tasks',
    Icons.checklist_rounded,
    Icons.checklist_rounded,
  ),
  _Destination(
    'Approvals',
    '/approvals',
    Icons.fact_check_outlined,
    Icons.fact_check,
  ),
  _Destination(
    'Integrations',
    '/integrations',
    Icons.hub_outlined,
    Icons.hub_rounded,
  ),
  _Destination(
    'Activity',
    '/activity',
    Icons.timeline_outlined,
    Icons.timeline_rounded,
  ),
];

class AppShell extends ConsumerWidget {
  const AppShell({required this.child, super.key});

  final Widget child;

  int _indexFor(String location) {
    final index = _destinations.indexWhere(
      (item) => location.startsWith(item.path),
    );
    return index < 0 ? 0 : index;
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final location = GoRouterState.of(context).uri.path;
    final selected = _indexFor(location);

    return LayoutBuilder(
      builder: (context, constraints) {
        final mobile = constraints.maxWidth < 720;
        final compact = constraints.maxWidth < 1120;
        final body = Column(
          children: [
            _TopBar(location: location),
            Expanded(child: child),
          ],
        );

        if (mobile) {
          return Scaffold(
            body: SafeArea(bottom: false, child: body),
            bottomNavigationBar: NavigationBar(
              selectedIndex: selected,
              onDestinationSelected: (index) =>
                  context.go(_destinations[index].path),
              destinations: _destinations
                  .map(
                    (item) => NavigationDestination(
                      icon: Icon(item.icon),
                      selectedIcon: Icon(item.selectedIcon),
                      label: item.label,
                    ),
                  )
                  .toList(growable: false),
            ),
          );
        }

        return Scaffold(
          body: SafeArea(
            child: Row(
              children: [
                _Sidebar(
                  selected: selected,
                  compact: compact,
                  onNavigate: (path) => context.go(path),
                ),
                Expanded(child: body),
              ],
            ),
          ),
        );
      },
    );
  }
}

class _Sidebar extends StatelessWidget {
  const _Sidebar({
    required this.selected,
    required this.compact,
    required this.onNavigate,
  });

  final int selected;
  final bool compact;
  final ValueChanged<String> onNavigate;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final divider = theme.dividerColor;
    final selectedColor = theme.colorScheme.primary;
    return Container(
      width: compact ? 82 : 246,
      decoration: BoxDecoration(
        color: theme.colorScheme.surface,
        border: Border(right: BorderSide(color: divider)),
      ),
      child: Column(
        crossAxisAlignment: compact
            ? CrossAxisAlignment.center
            : CrossAxisAlignment.stretch,
        children: [
          Padding(
            padding: EdgeInsets.fromLTRB(
              compact ? 12 : 22,
              22,
              compact ? 12 : 22,
              26,
            ),
            child: Row(
              mainAxisAlignment: compact
                  ? MainAxisAlignment.center
                  : MainAxisAlignment.start,
              children: [
                const _BrandMark(size: 34),
                if (!compact) ...[
                  const SizedBox(width: 11),
                  Text(
                    'aster',
                    style: theme.textTheme.titleLarge?.copyWith(
                      fontWeight: FontWeight.w700,
                      letterSpacing: -.7,
                    ),
                  ),
                ],
              ],
            ),
          ),
          if (!compact)
            Padding(
              padding: const EdgeInsets.fromLTRB(22, 0, 22, 12),
              child: Container(
                padding: const EdgeInsets.all(10),
                decoration: BoxDecoration(
                  color: theme.scaffoldBackgroundColor,
                  borderRadius: BorderRadius.circular(12),
                  border: Border.all(color: divider),
                ),
                child: Row(
                  children: [
                    Container(
                      width: 28,
                      height: 28,
                      decoration: BoxDecoration(
                        color: AppTokens.mint,
                        borderRadius: BorderRadius.circular(9),
                      ),
                      child: const Icon(
                        Icons.person_outline,
                        size: 16,
                        color: AppTokens.forest,
                      ),
                    ),
                    const SizedBox(width: 9),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            'Personal space',
                            style: theme.textTheme.labelMedium?.copyWith(
                              fontWeight: FontWeight.w700,
                            ),
                          ),
                          Text(
                            'Free workspace',
                            style: theme.textTheme.labelSmall?.copyWith(
                              color: theme.colorScheme.onSurfaceVariant,
                            ),
                          ),
                        ],
                      ),
                    ),
                    Icon(
                      Icons.expand_more,
                      size: 17,
                      color: theme.colorScheme.onSurfaceVariant,
                    ),
                  ],
                ),
              ),
            ),
          if (!compact) const _NavLabel('WORKSPACE'),
          ...List.generate(
            _destinations.length,
            (index) => _SidebarItem(
              destination: _destinations[index],
              selected: selected == index,
              compact: compact,
              activeColor: selectedColor,
              onTap: () => onNavigate(_destinations[index].path),
            ),
          ),
          if (!compact) ...[
            const _NavLabel('PREFERENCES'),
            _SidebarItem(
              destination: const _Destination(
                'Settings',
                '/settings',
                Icons.tune_outlined,
                Icons.tune_rounded,
              ),
              selected: false,
              compact: false,
              activeColor: selectedColor,
              onTap: () => onNavigate('/settings'),
            ),
          ] else ...[
            const Spacer(),
            IconButton(
              tooltip: 'Settings',
              onPressed: () => onNavigate('/settings'),
              icon: const Icon(Icons.tune_rounded),
            ),
          ],
          const Spacer(),
          if (!compact)
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 0, 16, 16),
              child: Container(
                padding: const EdgeInsets.all(13),
                decoration: BoxDecoration(
                  color: theme.scaffoldBackgroundColor,
                  borderRadius: BorderRadius.circular(14),
                ),
                child: Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Icon(Icons.shield_outlined, size: 18, color: selectedColor),
                    const SizedBox(width: 9),
                    Expanded(
                      child: Text(
                        'You stay in control. Aster asks before important actions.',
                        style: theme.textTheme.labelSmall?.copyWith(
                          height: 1.4,
                          color: theme.colorScheme.onSurfaceVariant,
                        ),
                      ),
                    ),
                  ],
                ),
              ),
            ),
          Padding(
            padding: EdgeInsets.fromLTRB(
              compact ? 10 : 18,
              10,
              compact ? 10 : 18,
              15,
            ),
            child: compact
                ? const CircleAvatar(
                    radius: 17,
                    backgroundColor: AppTokens.mint,
                    child: Text(
                      'N',
                      style: TextStyle(
                        color: AppTokens.forest,
                        fontWeight: FontWeight.w700,
                      ),
                    ),
                  )
                : Row(
                    children: [
                      const CircleAvatar(
                        radius: 17,
                        backgroundColor: AppTokens.mint,
                        child: Text(
                          'N',
                          style: TextStyle(
                            color: AppTokens.forest,
                            fontWeight: FontWeight.w700,
                          ),
                        ),
                      ),
                      const SizedBox(width: 10),
                      Expanded(
                        child: Text(
                          'Nithin',
                          style: theme.textTheme.labelLarge?.copyWith(
                            fontWeight: FontWeight.w700,
                          ),
                        ),
                      ),
                      Icon(
                        Icons.more_horiz,
                        color: theme.colorScheme.onSurfaceVariant,
                      ),
                    ],
                  ),
          ),
        ],
      ),
    );
  }
}

class _SidebarItem extends StatelessWidget {
  const _SidebarItem({
    required this.destination,
    required this.selected,
    required this.compact,
    required this.activeColor,
    required this.onTap,
  });

  final _Destination destination;
  final bool selected;
  final bool compact;
  final Color activeColor;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final color = selected ? activeColor : theme.colorScheme.onSurfaceVariant;
    return Padding(
      padding: EdgeInsets.symmetric(horizontal: compact ? 10 : 12, vertical: 2),
      child: Tooltip(
        message: compact ? destination.label : '',
        child: InkWell(
          onTap: onTap,
          borderRadius: BorderRadius.circular(11),
          child: Container(
            height: 42,
            padding: EdgeInsets.symmetric(horizontal: compact ? 0 : 11),
            decoration: BoxDecoration(
              color: selected
                  ? activeColor.withValues(alpha: .10)
                  : Colors.transparent,
              borderRadius: BorderRadius.circular(11),
            ),
            child: Row(
              mainAxisAlignment: compact
                  ? MainAxisAlignment.center
                  : MainAxisAlignment.start,
              children: [
                Icon(
                  selected ? destination.selectedIcon : destination.icon,
                  size: 19,
                  color: color,
                ),
                if (!compact) ...[
                  const SizedBox(width: 11),
                  Expanded(
                    child: Text(
                      destination.label,
                      style: theme.textTheme.labelLarge?.copyWith(
                        color: color,
                        fontWeight: selected
                            ? FontWeight.w700
                            : FontWeight.w500,
                      ),
                    ),
                  ),
                  if (destination.path == '/approvals')
                    const StatusPill(label: '1', color: AppTokens.amber),
                ],
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class _NavLabel extends StatelessWidget {
  const _NavLabel(this.label);
  final String label;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.fromLTRB(22, 22, 16, 8),
    child: Text(
      label,
      style: Theme.of(context).textTheme.labelSmall?.copyWith(
        color: AppTokens.mutedInk,
        letterSpacing: 1.1,
        fontWeight: FontWeight.w700,
        fontSize: 9,
      ),
    ),
  );
}

class _TopBar extends ConsumerWidget {
  const _TopBar({required this.location});
  final String location;

  String get _title => switch (location) {
    '/assistant' => 'Assistant',
    '/tasks' => 'Tasks',
    '/approvals' => 'Approvals',
    '/integrations' => 'Integrations',
    '/activity' => 'Activity',
    '/settings' => 'Settings',
    _ => 'Assistant',
  };

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final theme = Theme.of(context);
    final mode = ref.watch(themeModeProvider);
    return SizedBox(
      height: 66,
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 24),
        child: Row(
          children: [
            if (MediaQuery.sizeOf(context).width < 720) ...[
              const _BrandMark(size: 28),
              const SizedBox(width: 9),
            ],
            Text(
              _title,
              style: theme.textTheme.titleSmall?.copyWith(
                fontWeight: FontWeight.w600,
              ),
            ),
            const Spacer(),
            IconButton(
              tooltip: 'Toggle theme',
              onPressed: () => ref
                  .read(themeModeProvider.notifier)
                  .setMode(
                    mode == ThemeMode.dark ? ThemeMode.light : ThemeMode.dark,
                  ),
              icon: Icon(
                mode == ThemeMode.dark
                    ? Icons.light_mode_outlined
                    : Icons.dark_mode_outlined,
                size: 19,
              ),
            ),
            const SizedBox(width: 5),
            IconButton(
              tooltip: 'Open settings',
              onPressed: () => context.go('/settings'),
              icon: const CircleAvatar(
                radius: 15,
                backgroundColor: AppTokens.mint,
                child: Text(
                  'N',
                  style: TextStyle(
                    color: AppTokens.forest,
                    fontSize: 11,
                    fontWeight: FontWeight.w700,
                  ),
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _BrandMark extends StatelessWidget {
  const _BrandMark({required this.size});
  final double size;

  @override
  Widget build(BuildContext context) => Container(
    width: size,
    height: size,
    decoration: BoxDecoration(
      color: AppTokens.forest,
      borderRadius: BorderRadius.circular(size * .31),
    ),
    child: Icon(Icons.auto_awesome, color: Colors.white, size: size * .57),
  );
}
