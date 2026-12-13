import 'package:flutter_test/flutter_test.dart';
import 'package:universal_agentic_ai/core/network/request_id.dart';

void main() {
  test(
    'request IDs work on Web and remain distinct across rapid submissions',
    () {
      final ids = {
        for (var index = 0; index < 1000; index++) createRequestId(),
      };

      expect(ids.length, 1000);
      expect(ids.every((id) => id.length >= 16 && id.length <= 128), isTrue);
    },
  );
}
