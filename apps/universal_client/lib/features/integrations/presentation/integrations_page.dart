import 'package:dio/dio.dart';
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
      const _GoogleGmailConnection(),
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

class _GoogleGmailConnection extends ConsumerStatefulWidget {
  const _GoogleGmailConnection();

  @override
  ConsumerState<_GoogleGmailConnection> createState() =>
      _GoogleGmailConnectionState();
}

class _GoogleGmailConnectionState extends ConsumerState<_GoogleGmailConnection>
    with WidgetsBindingObserver {
  GmailStatus? _status;
  Uri? _authorizationUrl;
  String? _message;
  bool _busy = false;
  bool _accessConsent = false;
  bool _aiConsent = false;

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
    final api = ref.read(apiClientProvider);
    if (!api.hasAuth) {
      if (mounted) {
        setState(() {
          _status = null;
          _message = 'Sign in to connect Gmail.';
        });
      }
      return;
    }
    try {
      final status = await api.googleGmailStatus();
      if (mounted) {
        setState(() {
          _status = status;
          _accessConsent = status.accessConsent;
          _aiConsent = status.aiProcessingConsent;
          _message = null;
          if (status.connected) _authorizationUrl = null;
        });
      }
    } catch (error) {
      if (mounted) setState(() => _message = _gmailError(error));
    }
  }

  Future<void> _saveConsent({required bool access, required bool ai}) async {
    setState(() {
      _busy = true;
      _message = null;
    });
    try {
      await ref
          .read(apiClientProvider)
          .setGmailConsent(access: access, aiProcessing: access && ai);
      if (mounted) {
        setState(() {
          _accessConsent = access;
          _aiConsent = access && ai;
          _message = access ? 'Gmail access preference saved.' : 'Gmail access paused. Disconnect below to revoke Google access.';
        });
      }
      await _refresh();
    } catch (error) {
      if (mounted) setState(() => _message = _gmailError(error));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _prepare() async {
    final status = _status;
    if (status?.authorizationConfigured != true) {
      setState(
        () => _message = 'Google OAuth is not configured yet. Add the Gmail OAuth client settings to backend/.env, then restart the backend.',
      );
      return;
    }
    if (!_accessConsent) {
      setState(
        () => _message = 'Enable Gmail account access before connecting.',
      );
      return;
    }
    setState(() {
      _busy = true;
      _message = null;
    });
    try {
      final api = ref.read(apiClientProvider);
      await api.setGmailConsent(access: true, aiProcessing: _aiConsent);
      final url = await api.beginGoogleGmailAuthorization();
      if (mounted) {
        setState(() {
          _authorizationUrl = url;
          _message = 'Open Google to authorize Gmail, then return here to refresh status.';
        });
      }
    } catch (error) {
      if (mounted) setState(() => _message = _gmailError(error));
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
        setState(() => _message = 'Could not open your browser. Try again.');
      }
    } catch (_) {
      if (mounted) {
        setState(() => _message = 'Could not open your browser. Try again.');
      }
    }
  }

  Future<void> _disconnect() async {
    setState(() {
      _busy = true;
      _message = null;
    });
    try {
      await ref.read(apiClientProvider).disconnectGoogleGmail();
      await _refresh();
      if (mounted) {
        setState(() {
          _authorizationUrl = null;
          _message =
              'Gmail disconnected and its server-side token was revoked.';
        });
      }
    } catch (error) {
      if (mounted) setState(() => _message = _gmailError(error));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final status = _status;
    final connected = status?.connected == true;
    final accessPaused = connected && !_accessConsent;
    return SurfaceCard(
      padding: const EdgeInsets.all(17),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              const Icon(Icons.mail_outline_rounded, color: AppTokens.forest),
              const SizedBox(width: 12),
              Expanded(
                child: Text(
                  'Gmail',
                  style: Theme.of(context).textTheme.titleSmall
                      ?.copyWith(fontWeight: FontWeight.w700),
                ),
              ),
              StatusPill(
                label: accessPaused
                    ? 'Paused'
                    : connected
                    ? 'Connected'
                    : 'Not connected',
                color: accessPaused ? AppTokens.amber : AppTokens.forest,
              ),
            ],
          ),
          const SizedBox(height: 8),
          Text(
            'Gmail access is separate from Google Calendar. Aster keeps email bodies out of task history. Sending always shows a full message preview and requires your approval.',
            style: Theme.of(context).textTheme.bodySmall,
          ),
          const SizedBox(height: 9),
          Text(
            status?.syntheticTestOnly == true
                ? 'Synthetic test mode: search and reading are limited to the “${status?.syntheticTestLabel ?? 'ASTER_SYNTHETIC_TEST'}” Gmail label. Use a disposable account and synthetic messages only.'
                : 'Non-synthetic mail access requires an operator policy review before use.',
            style: Theme.of(context).textTheme.bodySmall?.copyWith(
              color: Theme.of(context).colorScheme.onSurfaceVariant,
              height: 1.4,
            ),
          ),
          Material(
            type: MaterialType.transparency,
            child: CheckboxListTile(
              contentPadding: EdgeInsets.zero,
              dense: true,
              value: _accessConsent,
              onChanged: _busy
                  ? null
                  : (value) => _saveConsent(
                      access: value == true,
                      ai: value == true && _aiConsent,
                    ),
              title: const Text('Allow Aster to access this Gmail account'),
              subtitle: const Text(
                'Google will show the exact requested permissions.',
              ),
            ),
          ),
          Material(
            type: MaterialType.transparency,
            child: CheckboxListTile(
              contentPadding: EdgeInsets.zero,
              dense: true,
              value: _aiConsent,
              onChanged:
                  _busy ||
                      _accessConsent == false ||
                      status?.contentProcessingAvailable != true
                  ? null
                  : (value) => _saveConsent(access: true, ai: value == true),
              title: const Text(
                'Allow synthetic email content to be sent to Gemini for summaries',
              ),
              subtitle: Text(
                status?.contentProcessingAvailable == true
                    ? 'This consent is optional and can be revoked separately.'
                    : 'Gemini email-content processing is disabled in the backend configuration.',
              ),
            ),
          ),
          if (status?.syntheticTestOnly == true &&
              status?.syntheticTestLabel != null) ...[
            const SizedBox(height: 4),
            Text(
              'Create the label “${status!.syntheticTestLabel}” and apply it only to synthetic test messages. Each message must also contain “${status.syntheticTestMarker ?? 'ASTER_SYNTHETIC_TEST'}” in its subject or body.',
              style: Theme.of(context).textTheme.bodySmall,
            ),
          ],
          if (connected) ...[
            const SizedBox(height: 5),
            Text(
              'Granted: ${status!.scopes.map((scope) => scope.split('/').last).join(', ')}',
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
                child: Text(connected ? 'Reconnect Gmail' : 'Connect Gmail'),
              ),
              if (_authorizationUrl != null)
                FilledButton(
                  onPressed: _busy ? null : _openGoogle,
                  child: const Text('Open Google'),
                ),
              if (connected)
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
}

String _gmailError(Object error) {
  final data = error is DioException ? error.response?.data : null;
  final detail = data is Map ? data['detail'] : null;
  final code = detail is Map ? detail['code'] as String? : null;
  return switch (code) {
    'gmail_access_consent_required' =>
      'Allow Gmail access above before connecting.',
    'gmail_ai_processing_disabled' => 'Email content cannot be sent to Gemini because that feature is disabled in backend settings.',
    'gmail_scope_missing' => 'Google did not grant the required Gmail permissions. Reconnect and review the requested scopes.',
    'google_oauth_not_configured' => 'Add the Gmail OAuth client settings to backend/.env and restart the backend.',
    'google_oauth_invalid_redirect' =>
      'The Gmail OAuth redirect URI does not match the backend callback URL.',
    'gmail_disconnect_failed' =>
      'Google could not revoke the Gmail connection. Try again.',
    _ =>
      error is DioException && error.response == null
          ? 'Could not reach the Aster backend. Check that it is running.'
          : 'Gmail could not complete that request. Review the setup and try again.',
  };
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
