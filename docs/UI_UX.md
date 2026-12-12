# UI/UX Direction

## Navigation and screens

- **Assistant:** primary workspace, command composer, suggestions, conversation, actual task events, cancel control, and approval entry point.
- **Tasks:** active, scheduled, completed, and failed tasks; detail view shows the original command, plan, steps, status, timestamps, result, and safe recovery actions.
- **Approvals:** dedicated center with exact action, service, affected recipient/device, parameters, cost/consequence when relevant, expiry, and explicit approve/decline controls.
- **Integrations:** connected, disconnected, simulated, and upcoming states; show capabilities and granted permissions before offering controls.
- **Activity:** verified action history, failures, approvals, and schedule history.
- **Profile/settings:** identity, theme, notifications, privacy, memory, permissions, and connected-device management as those features become real.

## Adaptive interaction

- **Mobile:** bottom navigation for Assistant, Tasks, Integrations, and Profile. Keep pending approvals visible from the assistant and show an unread badge; approval details use a full-height sheet or page with all material fields visible.
- **Tablet:** navigation rail plus assistant/task workspace; use a second pane for task details when width allows.
- **Desktop/Web:** collapsible sidebar for Assistant, Tasks, Approvals, Integrations, Activity, and Settings; center the interaction and show optional plan/context beside it. Support keyboard navigation and visible focus.

Display real backend task states such as planning, awaiting approval, executing, verifying, completed, partial, failed, and cancelled. Never fabricate progress. When using a mock, show “Demo” or “Simulated” at the point of action and result. Empty, loading, offline, permission-denied, and error states are part of each screen’s design.

For the first vertical slice, keep the surface area to authentication/connection, assistant workspace, approval detail, task status/detail, and integration status. Add memory management, connected-device management, and broad settings only when their backend capabilities exist.
