import 'dart:async';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import '../network/api_client.dart';
import '../network/api_providers.dart';

final themeModeProvider = NotifierProvider<ThemeModeController, ThemeMode>(
  ThemeModeController.new,
);

class ThemeModeController extends Notifier<ThemeMode> {
  @override
  ThemeMode build() {
    final api = ref.read(apiClientProvider);
    if (api.hasAuth) unawaited(_load(api));
    return ThemeMode.system;
  }

  void setMode(ThemeMode mode) {
    state = mode;
    final api = ref.read(apiClientProvider);
    if (api.hasAuth) unawaited(api.setThemePreference(mode.name));
  }

  void toggle() {
    setMode(state == ThemeMode.dark ? ThemeMode.light : ThemeMode.dark);
  }

  Future<void> _load(ApiClient api) async {
    try {
      final value = await api.getThemePreference();
      state = ThemeMode.values.firstWhere(
        (mode) => mode.name == value,
        orElse: () => ThemeMode.system,
      );
    } catch (_) {
      // Keep the local system theme if preferences are not reachable.
    }
  }
}

final demoNoticeProvider = NotifierProvider<DemoNoticeController, String?>(
  DemoNoticeController.new,
);

class DemoNoticeController extends Notifier<String?> {
  @override
  String? build() => null;

  void show(String message) => state = message;

  void clear() => state = null;
}
