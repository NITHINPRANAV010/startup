import 'package:dio/dio.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:universal_agentic_ai/core/models/task_models.dart';
import 'package:universal_agentic_ai/core/network/agent_workspace.dart';
import 'package:universal_agentic_ai/core/network/api_client.dart';
import 'package:universal_agentic_ai/core/network/api_providers.dart';

class _RecoveringApiClient extends ApiClient {
  _RecoveringApiClient({this.failFirstHealth = true});

  final bool failFirstHealth;
  int healthCalls = 0;
  final calls = <String>[];

  @override
  bool get hasAuth => true;

  @override
  Future<Map<String, Object?>> health() async {
    healthCalls++;
    calls.add('health');
    if (failFirstHealth && healthCalls == 1) {
      throw DioException(
        requestOptions: RequestOptions(path: '/health'),
        type: DioExceptionType.connectionError,
      );
    }
    return {'status': 'ok', 'ai_mode': 'live'};
  }

  @override
  Future<List<TaskSnapshot>> getTasks() async {
    calls.add('tasks');
    return const [];
  }

  @override
  Future<List<ApprovalInboxItem>> getApprovals() async {
    calls.add('approvals');
    return const [];
  }

  @override
  Future<List<TaskEventEnvelope>> getEvents() async {
    calls.add('events');
    return const [];
  }

  @override
  Future<List<BrowserSavedSession>> getBrowserSavedSessions() async => const [];
}

void main() {
  test(
    'authenticated empty workspace remains online with no selected task',
    () async {
      final api = _RecoveringApiClient(failFirstHealth: false);
      final container = ProviderContainer(
        overrides: [apiClientProvider.overrideWithValue(api)],
      );
      final subscription = container.listen(agentWorkspaceProvider, (_, _) {});
      addTearDown(subscription.close);
      addTearDown(container.dispose);

      final workspace = await container.read(agentWorkspaceProvider.future);

      expect(workspace.backendOnline, isTrue);
      expect(workspace.authReady, isTrue);
      expect(workspace.currentTask, isNull);
      expect(workspace.events, isEmpty);
    },
  );

  test('workspace retries an unavailable startup backend until health succeeds', () async {
    final api = _RecoveringApiClient();
    final container = ProviderContainer(
      overrides: [apiClientProvider.overrideWithValue(api)],
    );
    final subscription = container.listen(agentWorkspaceProvider, (_, _) {});
    addTearDown(subscription.close);
    addTearDown(container.dispose);

    final initial = await container.read(agentWorkspaceProvider.future);
    expect(initial.backendOnline, isFalse);
    expect(api.healthCalls, 1);

    await Future<void>.delayed(const Duration(seconds: 4));

    final recovered = container.read(agentWorkspaceProvider).asData?.value;
    expect(api.healthCalls, greaterThanOrEqualTo(2));
    expect(
      recovered?.backendOnline,
      isTrue,
      reason:
          'calls=${api.healthCalls}; methods=${api.calls}; message=${recovered?.message}',
    );
    expect(recovered?.authReady, isTrue);
  });
}
