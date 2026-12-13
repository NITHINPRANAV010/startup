import 'dart:math';

// Request IDs provide idempotency, not authentication or secrecy.
final _random = Random();
int _sequence = 0;

String createRequestId() => [
  DateTime.now().microsecondsSinceEpoch,
  _sequence++,
  _random.nextInt(1 << 30),
].join('-');
