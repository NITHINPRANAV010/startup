import 'package:material_ui/material_ui.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../../core/network/api_client.dart';
import '../../../core/network/api_providers.dart';

import '../../../core/theme/app_tokens.dart';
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
      const _GoogleCalendarConnection(),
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
    ],
  );
}

class _GoogleCalendarConnection extends ConsumerStatefulWidget {
  const _GoogleCalendarConnection();

  @override
  ConsumerState<_GoogleCalendarConnection> createState() =>
      _GoogleCalendarConnectionState();
}

class _GoogleCalendarConnectionState
    extends ConsumerState<_GoogleCalendarConnection>
    with WidgetsBindingObserver {
  GoogleCalendarStatus? _status;
  Uri? _authorizationUrl;
  String? _message;
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    WidgetsBinding.instance.addPostFrameCallback((_) => _refresh());
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) _refresh();
  }

  Future<void> _refresh() async {
    if (!ref.read(apiClientProvider).hasAuth) {
      if (mounted) {
        setState(() {
          _status = null;
          _message = 'Sign in to connect Google Calendar.';
        });
      }
      return;
    }
    try {
      final status = await ref.read(apiClientProvider).googleCalendarStatus();
      if (mounted) {
        setState(() {
          _status = status;
          _message = null;
          if (status.connected) _authorizationUrl = null;
        });
      }
    } catch (_) {
      if (mounted) {
        setState(
          () => _message = 'Unable to check Google Calendar connection. Check your session and backend.',
        );
      }
    }
  }

  Future<void> _prepare() async {
    setState(() {
      _busy = true;
      _message = null;
    });
    try {
      final url = await ref
          .read(apiClientProvider)
          .beginGoogleCalendarAuthorization();
      if (mounted) {
        setState(() {
          _authorizationUrl = url;
          _message =
              'Open Google to authorize, then return here and refresh status.';
        });
      }
    } catch (_) {
      if (mounted) {
        setState(
          () => _message = 'Could not start Google authorization. Check your sign-in and backend OAuth configuration.',
        );
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _openGoogle() async {
    final url = _authorizationUrl;
    if (url == null) return;
    try {
      if (!await launchUrl(url, mode: LaunchMode.externalApplication) &&
          mounted) {
        setState(
          () => _message = 'Could not open your browser. Check your browser settings and try again.',
        );
      }
    } catch (_) {
      if (mounted) {
        setState(
          () => _message = 'Could not open your browser. Check your browser settings and try again.',
        );
      }
    }
  }

  Future<void> _disconnect() async {
    setState(() {
      _busy = true;
      _message = null;
    });
    try {
      await ref.read(apiClientProvider).disconnectGoogleCalendar();
      await _refresh();
      if (mounted) {
        setState(() {
          _authorizationUrl = null;
          _message = 'Google Calendar disconnected.';
        });
      }
    } catch (_) {
      if (mounted) {
        setState(
          () => _message =
              'Disconnect failed. Check your connection and try again.',
        );
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) => SurfaceCard(
    padding: const EdgeInsets.all(17),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: [
            const Icon(Icons.calendar_month_rounded, color: AppTokens.forest),
            const SizedBox(width: 12),
            Expanded(
              child: Text(
                'Google Calendar',
                style: Theme.of(context).textTheme.titleSmall
                    ?.copyWith(fontWeight: FontWeight.w700),
              ),
            ),
            StatusPill(
              label: _status?.connected == true ? 'Connected' : 'Not connected',
              color: AppTokens.forest,
            ),
          ],
        ),
        const SizedBox(height: 8),
        Text(
          'Plan and create events after review. The default timezone is Asia/Kolkata; specify another timezone when needed.',
          style: Theme.of(context).textTheme.bodySmall,
        ),
        if (_status?.connected == true) ...[
          const SizedBox(height: 8),
          Text(
            'Granted: ${_status!.scopes.map((scope) => scope.split('/').last).join(', ')}',
            style: Theme.of(context).textTheme.bodySmall,
          ),
        ],
        const SizedBox(height: 12),
        Wrap(
          spacing: 8,
          runSpacing: 8,
          children: [
            OutlinedButton(
              onPressed: _busy ? null : _prepare,
              child: Text(
                _status?.connected == true
                    ? 'Reconnect'
                    : 'Connect Google Calendar',
              ),
            ),
            if (_authorizationUrl != null)
              FilledButton(
                onPressed: _busy ? null : _openGoogle,
                child: const Text('Open Google'),
              ),
            if (_status?.connected == true)
              OutlinedButton(
                onPressed: _busy ? null : _disconnect,
                child: const Text('Disconnect'),
              ),
            TextButton(
              onPressed: _busy ? null : _refresh,
              child: const Text('Refresh status'),
            ),
          ],
        ),
        if (_message != null) ...[
          const SizedBox(height: 8),
          Text(_message!, style: Theme.of(context).textTheme.bodySmall),
        ],
      ],
    ),
  );
}

class _IntegrationCard extends StatelessWidget {
  const _IntegrationCard({
    required this.name,
    required this.description,
    required this.icon,
    required this.status,
    required this.color,
  });
  final String name;
  final String description;
  final IconData icon;
  final String status;
  final Color color;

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
