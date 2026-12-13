import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';
import 'package:supabase_flutter/supabase_flutter.dart';

import '../../../core/providers/app_providers.dart';
import '../../../core/network/agent_workspace.dart';
import '../../../core/network/api_providers.dart';
import '../../../core/theme/app_tokens.dart';
import '../../../core/widgets/page_frame.dart';
import '../../../core/widgets/surface_card.dart';

class SettingsPage extends ConsumerWidget {
  const SettingsPage({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final mode = ref.watch(themeModeProvider);
    return PageFrame(
      maxWidth: 900,
      children: [
        const PageHeading(
          eyebrow: 'Make it yours',
          title: 'Settings',
          description:
              'Manage the way Aster looks and how connected actions will work.',
        ),
        const SizedBox(height: 24),
        Text(
          'Profile',
          style: Theme.of(context).textTheme.titleMedium
              ?.copyWith(fontWeight: FontWeight.w700),
        ),
        const SizedBox(height: 11),
        SurfaceCard(
          child: Row(
            children: [
              const CircleAvatar(
                radius: 23,
                backgroundColor: AppTokens.mint,
                child: Text(
                  'N',
                  style: TextStyle(
                    color: AppTokens.forest,
                    fontWeight: FontWeight.w800,
                  ),
                ),
              ),
              const SizedBox(width: 13),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      'Aster account',
                      style: Theme.of(context).textTheme.titleSmall
                          ?.copyWith(fontWeight: FontWeight.w700),
                    ),
                    Text(
                      'Sign in to load your private tasks and approvals.',
                      style: Theme.of(context).textTheme.bodySmall?.copyWith(
                        color: Theme.of(context).colorScheme.onSurfaceVariant,
                      ),
                    ),
                  ],
                ),
              ),
              const DemoBadge(label: 'BACKEND CONTROLLED'),
            ],
          ),
        ),
        const SizedBox(height: 12),
        const _AuthenticationSection(),
        const SizedBox(height: 22),
        Text(
          'Appearance',
          style: Theme.of(context).textTheme.titleMedium
              ?.copyWith(fontWeight: FontWeight.w700),
        ),
        const SizedBox(height: 11),
        SurfaceCard(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                'Color theme',
                style: Theme.of(context).textTheme.labelLarge
                    ?.copyWith(fontWeight: FontWeight.w700),
              ),
              const SizedBox(height: 5),
              Text(
                'Choose a theme for this device.',
                style: Theme.of(context).textTheme.bodySmall?.copyWith(
                  color: Theme.of(context).colorScheme.onSurfaceVariant,
                ),
              ),
              const SizedBox(height: 13),
              SegmentedButton<ThemeMode>(
                segments: const [
                  ButtonSegment(
                    value: ThemeMode.system,
                    icon: Icon(Icons.settings_suggest_outlined),
                    label: Text('System'),
                  ),
                  ButtonSegment(
                    value: ThemeMode.light,
                    icon: Icon(Icons.light_mode_outlined),
                    label: Text('Light'),
                  ),
                  ButtonSegment(
                    value: ThemeMode.dark,
                    icon: Icon(Icons.dark_mode_outlined),
                    label: Text('Dark'),
                  ),
                ],
                selected: {mode},
                onSelectionChanged: (value) =>
                    ref.read(themeModeProvider.notifier).setMode(value.first),
              ),
            ],
          ),
        ),
        const SizedBox(height: 22),
        Text(
          'Privacy and permissions',
          style: Theme.of(context).textTheme.titleMedium
              ?.copyWith(fontWeight: FontWeight.w700),
        ),
        const SizedBox(height: 11),
        const SurfaceCard(
          child: Column(
            children: [
              _PreferenceRow(
                icon: Icons.lock_outline_rounded,
                title: 'Connected accounts',
                detail: 'No services are connected yet.',
              ),
              Divider(height: 24),
              _PreferenceRow(
                icon: Icons.rule_outlined,
                title: 'Approval policy',
                detail:
                    'The backend will require approval for sensitive actions.',
              ),
              Divider(height: 24),
              _PreferenceRow(
                icon: Icons.memory_outlined,
                title: 'Assistant memory',
                detail: 'Memory controls will appear when supported by the backend.',
              ),
            ],
          ),
        ),
      ],
    );
  }
}

class _AuthenticationSection extends ConsumerStatefulWidget {
  const _AuthenticationSection();

  @override
  ConsumerState<_AuthenticationSection> createState() =>
      _AuthenticationSectionState();
}

class _AuthenticationSectionState
    extends ConsumerState<_AuthenticationSection> {
  final _email = TextEditingController();
  final _password = TextEditingController();
  bool _busy = false;
  String? _message;

  @override
  void dispose() {
    _email.dispose();
    _password.dispose();
    super.dispose();
  }

  Future<void> _signIn({required bool createAccount}) async {
    setState(() {
      _busy = true;
      _message = null;
    });
    try {
      final auth = Supabase.instance.client.auth;
      if (createAccount) {
        final response = await auth.signUp(
          email: _email.text.trim(),
          password: _password.text,
        );
        if (response.session == null) {
          _message = 'Check your email to confirm the account, then sign in.';
        } else {
          _message = 'Account created and signed in.';
        }
      } else {
        await auth.signInWithPassword(
          email: _email.text.trim(),
          password: _password.text,
        );
        _message = 'Signed in. Your backend tasks are loading.';
      }
      ref.invalidate(agentWorkspaceProvider);
      ref.invalidate(themeModeProvider);
    } on AuthException catch (error) {
      _message = error.message;
    } catch (_) {
      _message =
          'Authentication could not be completed. Check your connection.';
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final client = ref.read(apiClientProvider);
    if (!client.hasSupabaseAuth) {
      return SurfaceCard(
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Icon(Icons.info_outline_rounded),
            const SizedBox(width: 10),
            Expanded(
              child: Text(
                client.hasAuth
                    ? 'Local development authentication is active. Do not use this token mode for a deployed app.'
                    : 'Supabase sign-in is not configured. Set SUPABASE_URL and SUPABASE_PUBLISHABLE_KEY to enable account sign-in.',
                style: Theme.of(context).textTheme.bodySmall,
              ),
            ),
            const DemoBadge(label: 'DEV AUTH'),
          ],
        ),
      );
    }

    final session = Supabase.instance.client.auth.currentSession;
    if (session != null) {
      return SurfaceCard(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              session.user.email ?? 'Signed-in account',
              style: Theme.of(context).textTheme.titleSmall
                  ?.copyWith(fontWeight: FontWeight.w700),
            ),
            const SizedBox(height: 4),
            Text(
              'Supabase Auth session. Aster sends the access token to its backend over the configured API connection.',
              style: Theme.of(context).textTheme.bodySmall,
            ),
            const SizedBox(height: 12),
            OutlinedButton.icon(
              onPressed: _busy
                  ? null
                  : () async {
                      await Supabase.instance.client.auth.signOut();
                      ref.invalidate(agentWorkspaceProvider);
                      ref.invalidate(themeModeProvider);
                      if (mounted) setState(() => _message = 'Signed out.');
                    },
              icon: const Icon(Icons.logout_rounded, size: 17),
              label: const Text('Sign out'),
            ),
            if (_message != null) Text(_message!),
          ],
        ),
      );
    }

    return SurfaceCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            'Connect your account',
            style: Theme.of(context).textTheme.titleSmall
                ?.copyWith(fontWeight: FontWeight.w700),
          ),
          const SizedBox(height: 12),
          TextField(
            controller: _email,
            keyboardType: TextInputType.emailAddress,
            autofillHints: const [AutofillHints.email],
            decoration: const InputDecoration(labelText: 'Email'),
          ),
          const SizedBox(height: 10),
          TextField(
            controller: _password,
            obscureText: true,
            autofillHints: const [AutofillHints.password],
            decoration: const InputDecoration(labelText: 'Password'),
          ),
          const SizedBox(height: 12),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: [
              FilledButton(
                onPressed: _busy ? null : () => _signIn(createAccount: false),
                child: Text(_busy ? 'Connecting…' : 'Sign in'),
              ),
              OutlinedButton(
                onPressed: _busy ? null : () => _signIn(createAccount: true),
                child: const Text('Create account'),
              ),
            ],
          ),
          if (_message != null) ...[const SizedBox(height: 8), Text(_message!)],
        ],
      ),
    );
  }
}

class _PreferenceRow extends StatelessWidget {
  const _PreferenceRow({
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
      Icon(icon, size: 19, color: Theme.of(context).colorScheme.primary),
      const SizedBox(width: 11),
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
      Icon(
        Icons.chevron_right_rounded,
        size: 18,
        color: Theme.of(context).colorScheme.onSurfaceVariant,
      ),
    ],
  );
}
