# Milestone 6B — Intelligent Browser Interaction and Live Workspace

Status: verified; automated checks and the production Web build pass. The user confirmed the controlled task returned 9:30 AM; authenticated execution events and screenshot previews were also verified. Browsing remains restricted to the controlled fixture site.

## Implemented in this checkout

- Gemini can choose observed DOM/accessibility targets for link navigation, clicks, bounded scrolling, and synthetic field filling. It observes the page after each action. Password, upload, and submit controls are not exposed as actions; form submissions and all non-GET/network destinations remain blocked.
- Redacted Chromium JPEG frames are captured after page changes and actions. The selected element receives a visible outline in the pre-action frame. Sensitive form controls and common email, phone, and payment-number text patterns are masked before capture.
- Authenticated task WebSocket events carry screenshot frames during execution. A user-owned REST route can retrieve a recent frame after reconnect. Frames remain in bounded process memory for at most 15 minutes; the database stores only screenshot IDs and activity metadata, not image bytes. Frames disappear on eviction or backend restart.
- The Assistant shows current page title and URL, frames, action timeline, pause/resume/stop controls, and a full-screen view. Desktop uses an assistant/browser split; smaller layouts use an expandable preview. The Flutter implementation uses the shared client and backend API on each supported target.
- Pause and stop are checked between model/browser operations. A call already in flight is not interrupted; Stop means the task stops at the next safe checkpoint. Restarted active browser tasks are marked interrupted and are not automatically repeated.
- Screenshots are sent to Gemini only when the task asks for visual information or an observed actionable control lacks an accessible label. DOM and accessibility data remain the default. Visual content is untrusted input and cannot grant permissions.

## Limits and verification

- The only navigable content is the synthetic fixture website. There is no unrestricted web access, persistent browser profile, upload/download, account login, or consequential browser action.
- Screenshot masking is designed for the controlled synthetic fixture, not a guarantee that arbitrary third-party page content can be made safe. Do not enable external websites until redaction, egress isolation, prompt-injection handling, and independent verification are hardened and reviewed.
- Browser images are ephemeral. Persisted task history can show that a frame was captured, but the image may have expired. A missed frame can be retrieved only while it remains in this backend process's bounded cache.
- Multimodal Gemini calls are opt-in by visual need and incur normal model usage. No billing settings are changed by this implementation.
- Cancellation and pause are cooperative checkpoints, not OS-level process interruption. A model request or browser action in progress must return before the next control check.

Automated verification: backend tests and Ruff pass (two optional PostgreSQL-only tests are skipped in the default suite); Flutter formatting, analysis, and all 23 Flutter tests pass; the release Web build succeeds. FastAPI health and browser routes, plus the built Web preview, return successfully. The signed-in task returned 9:30 AM and was accepted by the user. The Milestone 6C verification session also checked persisted task events and authenticated screenshot previews.

Connectivity regression fixed: when a signed-in account had no selected task yet, the initial workspace load attempted to sort a constant empty screenshot-event list. The resulting exception was caught as a connection failure and mislabeled the healthy backend as offline. The workspace now sorts a mutable empty list, retries actual health checks every three seconds while offline, and stops retrying once the backend responds. Regression tests cover both the empty signed-in workspace and recovery after an initial failed health check.

## Local preview

Start FastAPI with `ENABLE_CONTROLLED_BROWSER=true` and `PLAYWRIGHT_BROWSERS_PATH` pointing to `backend/data/playwright-browsers`. Start the existing Flutter Web preview with the public Supabase settings already used by this development checkout. Sign in and ask Aster to find information on the controlled test site. The live page title, current fixture URL, actual captured frames, highlighted interactions, and event timeline appear in the Browser workspace. On desktop it appears beside the assistant; on mobile expand **Live browser workspace**.

## Visible Windows browser verification in progress

The controlled research task supports CONTROLLED_BROWSER_VISIBLE=true, which starts Chromium visibly with its sandbox requested. The local setting is enabled. The authenticated task regression exercises both headed and headless modes using the existing site and verifies page-observation records. Manual confirmation of the live application, event stream, pause, resume and stop remains pending. Public websites remain disabled.

A bounded test used the current restricted command process, confirmed to have an AppContainer token. That process could read the project environment file and list the user profile. TCP connection attempts to localhost and the metadata address did not connect, but the outcome does not establish a comprehensive egress policy. Chromium launch with its sandbox enabled failed when its crash server failed to launch after a named-pipe error. These observations describe this particular container configuration, not every possible AppContainer policy. A suitable independent filesystem and network boundary is not yet verified.

If a separately configured Windows AppContainer cannot satisfy those requirements, a dedicated remote virtual machine with independently enforced egress and short-lived browser sessions is an alternative to evaluate before implementation. The deferred WSL worker remains disabled.
