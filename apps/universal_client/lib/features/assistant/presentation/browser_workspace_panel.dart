import 'dart:typed_data';

import 'package:material_ui/material_ui.dart';

import '../../../core/models/task_models.dart';
import '../../../core/theme/app_tokens.dart';

class BrowserWorkspacePanel extends StatelessWidget {
  const BrowserWorkspacePanel({
    required this.task,
    required this.events,
    required this.images,
    required this.onPause,
    required this.onResume,
    required this.onStop,
    this.compact = false,
    super.key,
  });

  final TaskSnapshot task;
  final List<TaskEventEnvelope> events;
  final Map<String, Uint8List> images;
  final VoidCallback onPause;
  final VoidCallback onResume;
  final VoidCallback onStop;
  final bool compact;

  List<TaskEventEnvelope> get _browserEvents =>
      events
          .where(
            (event) =>
                event.taskId == task.id && event.type.startsWith('browser.'),
          )
          .toList()
        ..sort((left, right) => left.sequence.compareTo(right.sequence));

  TaskEventEnvelope? get _latestPage {
    for (final event in _browserEvents.reversed) {
      if (event.type == 'browser.page_observed' ||
          event.type == 'browser.screenshot_captured') {
        return event;
      }
    }
    return null;
  }

  Uint8List? get _latestImage {
    for (final event in _browserEvents.reversed) {
      if (event.type != 'browser.screenshot_captured') continue;
      final id = event.data['screenshot_id'];
      if (id is String && images[id] != null) return images[id];
    }
    return null;
  }

  bool get _isBrowserTask =>
      task.browserActive ||
      task.selectedTools.contains('controlled_browser_research') ||
      _browserEvents.isNotEmpty;

  @override
  Widget build(BuildContext context) {
    if (!_isBrowserTask) return const SizedBox.shrink();
    if (compact) {
      return Padding(
        padding: const EdgeInsets.only(top: 10),
        child: _surface(
          context,
          child: ExpansionTile(
            key: PageStorageKey('browser-workspace-${task.id}'),
            initiallyExpanded: task.browserActive,
            tilePadding: const EdgeInsets.symmetric(horizontal: 16),
            childrenPadding: const EdgeInsets.fromLTRB(12, 0, 12, 12),
            title: const Text('Live browser workspace'),
            subtitle: Text(_locationLabel),
            leading: const Icon(Icons.language_rounded),
            children: [_body(context, compact: true)],
          ),
        ),
      );
    }
    return ColoredBox(
      color: Theme.of(context).colorScheme.surface,
      child: SafeArea(
        left: false,
        child: Padding(
          padding: const EdgeInsets.fromLTRB(20, 18, 20, 16),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              _header(context),
              const SizedBox(height: 14),
              Expanded(child: _body(context)),
            ],
          ),
        ),
      ),
    );
  }

  Widget _surface(BuildContext context, {required Widget child}) => Material(
    color: Theme.of(context).colorScheme.surface,
    shape: RoundedRectangleBorder(
      borderRadius: BorderRadius.circular(AppTokens.radiusMedium),
      side: BorderSide(color: Theme.of(context).dividerColor),
    ),
    clipBehavior: Clip.antiAlias,
    child: child,
  );

  Widget _body(BuildContext context, {bool compact = false}) => Column(
    crossAxisAlignment: CrossAxisAlignment.stretch,
    children: [
      _header(context),
      const SizedBox(height: 12),
      if (compact)
        SizedBox(height: 250, child: _preview(context))
      else
        Expanded(child: _preview(context)),
      const SizedBox(height: 8),
      Text(
        'Controlled test site · private fields masked · preview expires after 15 minutes',
        style: Theme.of(context).textTheme.labelSmall
            ?.copyWith(color: Theme.of(context).colorScheme.onSurfaceVariant),
      ),
      const SizedBox(height: 12),
      _timeline(context),
      if (task.browserActive) ...[
        const SizedBox(height: 12),
        _controls(context),
      ],
    ],
  );

  Widget _header(BuildContext context) {
    final theme = Theme.of(context);
    final latest = _latestPage;
    final active = task.browserActive;
    final label = task.cancellationRequested
        ? 'Stopping'
        : task.browserPaused
        ? 'Paused'
        : active
        ? _activeActionLabel
        : task.status == TaskStatus.completed
        ? 'Verified'
        : task.status == TaskStatus.cancelled
        ? 'Stopped'
        : 'Finished';
    final accent = task.browserPaused
        ? AppTokens.amber
        : active
        ? AppTokens.forest
        : theme.colorScheme.onSurfaceVariant;
    return Row(
      children: [
        Icon(Icons.language_rounded, color: accent, size: 20),
        const SizedBox(width: 9),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                latest?.data['title'] as String? ?? 'Controlled browser',
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: theme.textTheme.titleSmall?.copyWith(
                  fontWeight: FontWeight.w700,
                ),
              ),
              Text(
                latest?.data['url'] as String? ?? _originLabel,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: theme.textTheme.labelSmall?.copyWith(
                  color: theme.colorScheme.onSurfaceVariant,
                ),
              ),
            ],
          ),
        ),
        const SizedBox(width: 8),
        _StatusTag(label: label, color: accent),
        IconButton(
          tooltip: 'Expand browser workspace',
          onPressed: () => _openFullScreen(context),
          icon: const Icon(Icons.open_in_full_rounded, size: 18),
        ),
      ],
    );
  }

  String get _activeActionLabel {
    TaskEventEnvelope? started;
    for (final event in _browserEvents) {
      if (event.type == 'browser.action_started') started = event;
    }
    if (started == null) return 'Working';
    final active = started;
    final action = active.data['action'] as String?;
    final target = active.data['target'];
    final hasCompleted = _browserEvents.any(
      (event) =>
          event.type == 'browser.action_completed' &&
          event.sequence > active.sequence &&
          event.data['action'] == action &&
          event.data['target'] == target,
    );
    if (hasCompleted) return 'Working';
    return switch (action) {
      'navigation' => 'Opening page',
      'click' => 'Clicking',
      'fill' => 'Filling field',
      'scroll' => 'Scrolling',
      _ => 'Working',
    };
  }

  Widget _preview(BuildContext context) {
    final image = _latestImage;
    final theme = Theme.of(context);
    return Container(
      constraints: const BoxConstraints(minHeight: 190),
      decoration: BoxDecoration(
        color: const Color(0xFF15191E),
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: theme.dividerColor),
      ),
      clipBehavior: Clip.antiAlias,
      child: image == null
          ? Center(
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  if (task.browserActive)
                    const SizedBox.square(
                      dimension: 22,
                      child: CircularProgressIndicator(strokeWidth: 2),
                    )
                  else
                    const Icon(
                      Icons.photo_outlined,
                      color: Colors.white54,
                      size: 28,
                    ),
                  const SizedBox(height: 10),
                  Text(
                    task.browserActive
                        ? 'Waiting for the first browser frame…'
                        : 'The temporary preview has expired.',
                    style: theme.textTheme.bodySmall?.copyWith(
                      color: Colors.white70,
                    ),
                  ),
                ],
              ),
            )
          : InteractiveViewer(
              minScale: 1,
              maxScale: 3,
              child: Center(
                child: Image.memory(
                  image,
                  fit: BoxFit.contain,
                  gaplessPlayback: true,
                  errorBuilder: (_, _, _) => const Text(
                    'Browser screenshot could not be displayed.',
                    style: TextStyle(color: Colors.white70),
                  ),
                ),
              ),
            ),
    );
  }

  Widget _timeline(BuildContext context) {
    final theme = Theme.of(context);
    final recent = _browserEvents.reversed.take(6).toList();
    if (recent.isEmpty) {
      return Text(
        'Browser activity will appear here as Aster works.',
        style: theme.textTheme.bodySmall?.copyWith(
          color: theme.colorScheme.onSurfaceVariant,
        ),
      );
    }
    return ConstrainedBox(
      constraints: const BoxConstraints(maxHeight: 190),
      child: ListView.separated(
        shrinkWrap: true,
        itemCount: recent.length,
        separatorBuilder: (_, _) => const SizedBox(height: 8),
        itemBuilder: (context, index) {
          final event = recent[index];
          final (icon, text) = _eventLabel(event);
          return Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Icon(icon, size: 16, color: theme.colorScheme.onSurfaceVariant),
              const SizedBox(width: 9),
              Expanded(
                child: Text(
                  text,
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                  style: theme.textTheme.bodySmall,
                ),
              ),
            ],
          );
        },
      ),
    );
  }

  Widget _controls(BuildContext context) {
    final theme = Theme.of(context);
    return Wrap(
      alignment: WrapAlignment.end,
      spacing: 8,
      runSpacing: 8,
      children: [
        OutlinedButton.icon(
          onPressed: task.cancellationRequested
              ? null
              : task.browserPaused
              ? onResume
              : onPause,
          icon: Icon(
            task.browserPaused ? Icons.play_arrow_rounded : Icons.pause_rounded,
            size: 18,
          ),
          label: Text(task.browserPaused ? 'Resume' : 'Pause'),
        ),
        FilledButton.tonalIcon(
          onPressed: task.cancellationRequested ? null : onStop,
          style: FilledButton.styleFrom(
            foregroundColor: theme.colorScheme.error,
          ),
          icon: const Icon(Icons.stop_rounded, size: 18),
          label: Text(task.cancellationRequested ? 'Stopping…' : 'Stop'),
        ),
      ],
    );
  }

  Future<void> _openFullScreen(BuildContext context) async {
    await Navigator.of(context).push<void>(
      MaterialPageRoute<void>(
        builder: (_) => Scaffold(
          appBar: AppBar(
            title: const Text('Browser workspace'),
            leading: IconButton(
              tooltip: 'Close expanded browser workspace',
              onPressed: () => Navigator.of(context).pop(),
              icon: const Icon(Icons.close_rounded),
            ),
          ),
          body: SafeArea(
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                children: [
                  _header(context),
                  const SizedBox(height: 14),
                  Expanded(child: _preview(context)),
                  const SizedBox(height: 10),
                  _timeline(context),
                  if (task.browserActive) ...[
                    const SizedBox(height: 12),
                    _controls(context),
                  ],
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }

  String get _locationLabel {
    final latest = _latestPage;
    final path = latest?.data['path'] as String?;
    return path == null ? 'Controlled test website' : '$_originLabel$path';
  }

  static (IconData, String) _eventLabel(TaskEventEnvelope event) {
    final target = event.data['target'] as String?;
    final action = event.data['action'] as String?;
    final title = event.data['title'] as String?;
    final path = event.data['path'] as String?;
    return switch (event.type) {
      'browser.session_started' => (
        Icons.play_circle_outline_rounded,
        'Browser session started',
      ),
      'browser.page_observed' => (
        Icons.language_rounded,
        'Opened ${title ?? path ?? 'page'}',
      ),
      'browser.action_started' => (
        Icons.touch_app_outlined,
        '${_actionName(action)} · ${target ?? 'page'}',
      ),
      'browser.action_completed' => (
        Icons.check_circle_outline_rounded,
        '${_actionName(action)} completed',
      ),
      'browser.screenshot_captured' => (
        Icons.screenshot_monitor_rounded,
        'Redacted browser frame captured',
      ),
      'browser.paused' => (Icons.pause_circle_outline_rounded, 'Paused'),
      'browser.resumed' => (Icons.play_arrow_rounded, 'Resumed'),
      'browser.stop_requested' => (
        Icons.stop_circle_outlined,
        'Stopping after current step',
      ),
      'browser.session_closed' => (
        Icons.task_alt_rounded,
        'Browser session closed',
      ),
      _ => (Icons.circle_outlined, 'Browser activity'),
    };
  }

  static String _actionName(String? action) => switch (action) {
    'navigation' => 'Open page',
    'click' => 'Click',
    'fill' => 'Fill field',
    'scroll' => 'Scroll',
    _ => 'Browser action',
  };
}

const _originLabel = 'https://aster-test.invalid';

class _StatusTag extends StatelessWidget {
  const _StatusTag({required this.label, required this.color});
  final String label;
  final Color color;

  @override
  Widget build(BuildContext context) => Container(
    padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 5),
    decoration: BoxDecoration(
      color: color.withValues(alpha: .11),
      borderRadius: BorderRadius.circular(30),
    ),
    child: Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        Container(
          width: 6,
          height: 6,
          decoration: BoxDecoration(color: color, shape: BoxShape.circle),
        ),
        const SizedBox(width: 6),
        Text(
          label,
          style: Theme.of(context).textTheme.labelSmall
              ?.copyWith(color: color, fontWeight: FontWeight.w700),
        ),
      ],
    ),
  );
}
