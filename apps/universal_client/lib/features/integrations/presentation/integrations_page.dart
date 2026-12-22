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
      const SizedBox(height: 10),
      const _WindowsComputerUseConnection(),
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

class _WindowsComputerUseConnection extends ConsumerStatefulWidget {
  const _WindowsComputerUseConnection();

  @override
  ConsumerState<_WindowsComputerUseConnection> createState() =>
      _WindowsComputerUseConnectionState();
}

class _WindowsComputerUseConnectionState
    extends ConsumerState<_WindowsComputerUseConnection> {
  ComputerUseSession? _status;
  List<ComputerUseTarget> _targets = const [];
  String? _message;
  bool _busy = false;
  bool _available = true;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _refresh());
  }

  Future<void> _refresh() async {
    final api = ref.read(apiClientProvider);
    if (!api.hasAuth) {
      if (mounted) {
        setState(() {
          _status = null;
          _targets = const [];
          _message = 'Sign in to connect this Windows device.';
        });
      }
      return;
    }
    try {
      final status = await api.computerUseSession();
      List<ComputerUseTarget> targets = const [];
      String? targetMessage;
      if (status.active) {
        try {
          targets = await api.getComputerUseTargets();
        } catch (error) {
          targetMessage = _computerUseError(error);
        }
      }
      if (mounted) {
        setState(() {
          _status = status;
          _targets = targets;
          _available = true;
          _message = status.active
              ? targetMessage ??
                    'Control is active until ${status.expiresAt?.toLocal() ?? 'session expiry'}.${targets.isEmpty ? ' No blank single-tab Notepad windows are available for manual selection.' : ''}'
              : null;
        });
      }
    } catch (error) {
      final code = _computerUseErrorCode(error);
      if (mounted) {
        setState(() {
          _available = code != 'computer_use_disabled';
          _status = null;
          _message = _computerUseError(error);
        });
      }
    }
  }

  Future<void> _refreshTargets() async {
    setState(() {
      _busy = true;
      _message = null;
    });
    try {
      final targets = await ref.read(apiClientProvider).getComputerUseTargets();
      if (mounted) {
        setState(() {
          _targets = targets;
          _message = targets.isEmpty
              ? 'No blank single-tab Notepad windows are available for manual selection.'
              : 'Found ${targets.length} blank single-tab Notepad window${targets.length == 1 ? '' : 's'}. Choose only the document you intend Aster to use.';
        });
      }
    } catch (error) {
      if (mounted) setState(() => _message = _computerUseError(error));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _selectManualTarget() async {
    if (_targets.isEmpty) {
      await _refreshTargets();
      return;
    }
    String? selectedId;
    final selected = await showDialog<ComputerUseTarget>(
      context: context,
      builder: (context) => StatefulBuilder(
        builder: (context, updateDialog) => AlertDialog(
          title: const Text('Choose a blank Notepad document'),
          content: SizedBox(
            width: 480,
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                const Text(
                  'Choose one exact window. Aster lists only blank documents with at most one tab. This choice applies once and expires after two minutes. Text entry still needs a separate approval showing the exact text.',
                ),
                const SizedBox(height: 12),
                RadioGroup<String>(
                  groupValue: selectedId,
                  onChanged: (value) => updateDialog(() => selectedId = value),
                  child: Column(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      for (final target in _targets)
                        RadioListTile<String>(
                          value: target.id,
                          title: Text(target.windowTitle),
                          subtitle: Text(
                            'Window ${target.windowId} · ${target.tabTitle}',
                          ),
                          dense: true,
                          contentPadding: EdgeInsets.zero,
                        ),
                    ],
                  ),
                ),
              ],
            ),
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.of(context).pop(),
              child: const Text('Cancel'),
            ),
            FilledButton(
              onPressed: selectedId == null
                  ? null
                  : () => Navigator.of(context).pop(
                      _targets.firstWhere((target) => target.id == selectedId),
                    ),
              child: const Text('Use this document once'),
            ),
          ],
        ),
      ),
    );
    if (selected == null || !mounted) return;
    setState(() {
      _busy = true;
      _message = null;
    });
    try {
      await ref.read(apiClientProvider).selectComputerUseTarget(selected.id);
      if (mounted) {
        setState(() {
          _targets = const [];
          _message =
              'Selected window ${selected.windowId} (${selected.tabTitle}) for the next Notepad task. The selection expires in two minutes and can be used once.';
        });
      }
    } catch (error) {
      if (mounted) setState(() => _message = _computerUseError(error));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _connect() async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Allow Notepad control on this device?'),
        content: const Text(
          'For 15 minutes, Aster can open a new Notepad window and inspect its accessible controls. '
          'Typing remains blocked until you review and approve the exact text in Aster. '
          'Aster will not save, overwrite, or delete files and cannot run shell commands. '
          'The local emergency stop is Ctrl+Alt+F12. Disconnecting returns control to you.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(context).pop(false),
            child: const Text('Cancel'),
          ),
          FilledButton(
            onPressed: () => Navigator.of(context).pop(true),
            child: const Text('Allow for 15 minutes'),
          ),
        ],
      ),
    );
    if (confirmed != true || !mounted) return;
    setState(() {
      _busy = true;
      _message = null;
    });
    try {
      final status = await ref.read(apiClientProvider).connectComputerUse();
      if (mounted) {
        setState(() {
          _status = status;
          _targets = const [];
          _available = true;
          _message = status.active
              ? 'Notepad-only control is active for 15 minutes. Stop locally with ${status.emergencyStopHotkey}.'
              : 'The backend did not activate Windows control.';
        });
      }
    } catch (error) {
      if (mounted) setState(() => _message = _computerUseError(error));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _disconnect() async {
    setState(() {
      _busy = true;
      _message = null;
    });
    try {
      final status = await ref.read(apiClientProvider).disconnectComputerUse();
      if (mounted) {
        setState(() {
          _status = status;
          _targets = const [];
          _message =
              'Windows control stopped. You can now use Notepad directly.';
        });
      }
    } catch (error) {
      if (mounted) setState(() => _message = _computerUseError(error));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final active = _status?.active == true;
    return SurfaceCard(
      padding: const EdgeInsets.all(17),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              const Icon(
                Icons.desktop_windows_outlined,
                color: AppTokens.forest,
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Text(
                  'Windows Computer Use',
                  style: Theme.of(context).textTheme.titleSmall
                      ?.copyWith(fontWeight: FontWeight.w700),
                ),
              ),
              StatusPill(
                label: active ? 'Connected' : 'Not connected',
                color: active ? AppTokens.forest : AppTokens.amber,
              ),
            ],
          ),
          const SizedBox(height: 8),
          Text(
            'Development preview for this Windows device. Aster can open and inspect Notepad. If activation is ambiguous, you can explicitly select a blank single-tab document below. Each text entry still requires separate approval of the exact content. Documents stay unsaved.',
            style: Theme.of(context).textTheme.bodySmall,
          ),
          const SizedBox(height: 7),
          Text(
            'The backend uses Windows UI Automation under your normal Windows account. No shell or arbitrary application launch is available. If you take over the window, disconnect Aster before continuing manually.',
            style: Theme.of(context).textTheme.bodySmall?.copyWith(
              color: Theme.of(context).colorScheme.onSurfaceVariant,
              height: 1.4,
            ),
          ),
          if (active) ...[
            const SizedBox(height: 7),
            Text(
              'Local emergency stop: ${_status!.emergencyStopHotkey}. Active until ${_status!.expiresAt?.toLocal() ?? 'session expiry'}.',
              style: Theme.of(context).textTheme.bodySmall,
            ),
          ],
          const SizedBox(height: 12),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: [
              OutlinedButton(
                onPressed: _busy || !_available ? null : _connect,
                child: Text(
                  active ? 'Reconnect Windows control' : 'Connect this device',
                ),
              ),
              if (active)
                OutlinedButton(
                  onPressed: _busy ? null : _disconnect,
                  child: const Text('Disconnect and take over'),
                ),
              if (active)
                OutlinedButton(
                  onPressed: _busy ? null : _selectManualTarget,
                  child: Text(
                    _targets.isEmpty
                        ? 'Find blank Notepad windows'
                        : 'Select a Notepad window manually',
                  ),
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

String? _computerUseErrorCode(Object error) {
  if (error is! DioException) return null;
  final detail = error.response?.data;
  return detail is Map && detail['detail'] is Map
      ? (detail['detail'] as Map)['code'] as String?
      : null;
}

String _computerUseError(Object error) {
  final code = _computerUseErrorCode(error);
  return switch (code) {
    'computer_use_disabled' => 'Windows Computer Use is disabled. Set ENABLE_WINDOWS_COMPUTER_USE=true in the backend environment and restart FastAPI.',
    'computer_use_local_device_only' => 'Computer Use is available only when Aster is opened on the same device as its Windows backend.',
    'computer_use_windows_only' => 'This backend is not running on Windows, so it cannot control this device.',
    'computer_use_administrator_not_allowed' => 'For safety, Windows Computer Use must run without Administrator privileges. Restart FastAPI as a normal user.',
    'computer_use_pywinauto_unavailable' => 'Install the optional backend dependency with uv sync --extra dev --extra windows-computer-use, then restart FastAPI.',
    'computer_use_notepad_editor_unavailable' => 'Aster could not identify one editable document in this Notepad window. No text was entered. Keep the window open and reconnect the device before retrying.',
    'computer_use_notepad_editor_read_only' => 'The selected Notepad document is read-only. Aster did not enter any text.',
    'computer_use_runtime_unavailable' => 'Windows UI Automation could not initialize. Restart FastAPI in the interactive desktop session and try again.',
    'computer_use_emergency_stop_unavailable' => 'The emergency-stop shortcut could not be registered. Close any application using Ctrl+Alt+F12 and retry.',
    'computer_use_manual_target_expired_or_unowned' => 'That manual Notepad selection expired or belongs to another signed-in user. Refresh the blank-window list and select again.',
    'computer_use_manual_target_changed' => 'The selected Notepad window or document changed. Aster did not bind to it. Refresh the list and choose the intended blank document again.',
    'computer_use_session_expired_or_cancelled' => 'Windows Computer Use is not active for this account. Reconnect the device before selecting a Notepad window.',
    'computer_device_owned_by_another_user' => 'This Windows device is already connected to another Aster account. Disconnect that account first.',
    _ =>
      error is DioException && error.response == null
          ? 'Could not reach the Aster backend. Check that it is running.'
          : 'Windows control could not be enabled. Review the backend error and retry.',
  };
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
