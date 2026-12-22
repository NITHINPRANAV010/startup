# Milestone 7 technology and framework evaluation

Reviewed 22 December 2026 for the Windows Notepad vertical slice and executor boundary.

## Architecture decision

Keep Gemini function calling and Aster's custom orchestrator. It already performs dynamic tool selection, task orchestration, permissions, approvals, event persistence, cancellation checks, and verification. Keep FastAPI, Flutter, Supabase, PostgreSQL, and the existing safety systems. The Windows adapter is independent of the orchestration implementation and is registered through Aster's existing typed tool registry.

Do not add LangGraph in Milestone 7A. It would add graph state beside Aster's durable task and approval records without solving a demonstrated need in the Notepad workflow. Reconsider only for complex multi-application workflows, restart checkpoints, recovery, human takeover/resume, and dynamic replanning that measurably strain the current engine. Any future graph must delegate approval, permissions, duplicate safeguards, action execution, and authoritative task state to Aster. Graph replay must never repeat a consequential action.

## Windows UI control options

| Option | Licensing and compatibility | Tradeoff and decision |
| --- | --- | --- |
| Windows UI Automation APIs | Built into Windows and exposed to clients through COM. Windows ARM64 is supported by the operating system. | Lowest-level supported semantic API. Direct COM plumbing would add custom interop and control-pattern code to the Python backend. Keep it underneath a small adapter. Microsoft recommends desktop-wide UIA calls on a separate, windowless MTA thread. |
| `pywinauto` UIA backend | BSD-3-Clause. Stable `pywinauto` 0.6.9 was released in January 2025. A `1.0.0b1` prerelease appeared in October 2026 with a broad refactor and beta backends, so it is not adopted before the stable Windows UIA path is validated. The runtime wheel is pure Python. Its Windows interop stack uses `pywin32` and `comtypes`. PyPI publishes `pywin32` 312 ARM64 wheels, including CPython 3.11, and `comtypes` is pure Python. | Retain the current library. All adapter operations now run on one dedicated in-process COM MTA thread, outside FastAPI request threads. This gives UIA a stable apartment and serializes access without adding another service. Actual laptop ARM64 validation remains pending. |
| Python `uiautomation` | Apache-2.0, pure Python, with `comtypes`. Its published package page lists x86/x64 support, not ARM64, and its latest release is older than current `pywinauto` source activity. | Viable semantic UIA wrapper but less suitable for the Snapdragon target without ARM64 confirmation. Do not add a second runtime UIA library. |
| FlaUI | MIT-licensed .NET UI Automation library. Current UIA3 source targets Windows .NET frameworks including .NET 8 and .NET 10. Microsoft supports .NET on ARM-based Windows PCs. | Technically capable, but this environment has no .NET SDK and no comparative live test has shown a reliability advantage. A separate worker would add deployment and IPC, while an in-process bridge would add another runtime. Revisit only if Python UIA fails a required scenario. |
| Microsoft WinApp CLI | MIT-licensed public preview. Release 0.9.0 was published 21 December 2026. The releases provide x64 and ARM64 binaries. Its `winapp ui` commands inspect and interact with UIA elements. The project is actively developed. | Useful optional developer inspection tool. It is not installed in this environment, is not a backend runtime dependency, and must not be invoked by the model. |
| PyAutoGUI / coordinate automation | BSD-3-Clause; coordinate control is independent of UIA semantics and has a wider effect on the desktop. | Defer. It is unnecessary for Notepad and would complicate focus, display scaling, and target isolation. |

## Execution boundary and process evaluation

The authenticated FastAPI command endpoint is synchronous, so FastAPI runs it in a request worker. Passing UIA calls through whichever request worker happens to run a task risks apartment inconsistency and can block that worker during slow COM calls. Aster now submits adapter operations to a dedicated, serialized worker thread initialized as a COM MTA. It creates no windows. Device session checks, approval, target identity, cancellation checks, and result verification remain in the existing adapter and orchestrator. The executor accepts internal callables only and does not expose an endpoint, script runner, process launcher, or model-generated command interface.

A separate user-level executor process was evaluated. It could contain a native crash or a permanently hung COM call and let FastAPI remain more responsive. It would also require a local IPC protocol to forward owner, device grant, task, target, approval, cancellation, and result state. Because it would run under the same signed-in user, a child process would not itself create a Windows security boundary. A named pipe would need a current-user SID ACL, one-use launch authentication, peer-process validation, a versioned allow-listed protocol, strict message limits, and no generic command operation. Terminating a worker during a UIA write could not undo a write already dispatched and would require an `outcome_unknown` state. No live failure has yet demonstrated that the in-process MTA worker is insufficient, so defer the process split. Revisit it if actual tests show COM hangs, crashes, or inability to service cancellation safely.

This executor is reusable beneath app-specific adapters. Future app profiles should expose narrow typed operations over window discovery, accessibility inspection, value entry, observation, verification, and stop signals. The Notepad profile continues to own Notepad document/tab invariants. A UIA worker is an execution boundary, not an authorization boundary.

## ARM64 and host evidence

This session's read-only `IsWow64Process2` check reports an ARM64 native Windows host. The backend interpreter executable is an AMD64 CPython 3.11.15 build, so this verifies the current x64-emulated Python path on ARM64, not native Python ARM64. `pywinauto` 0.6.9 and `comtypes` 1.5.0 import, and the independent COM worker test reports an MTA apartment on this host. PyPI's package metadata includes CPython 3.11 Windows ARM64 `pywin32` wheels, and `comtypes` publishes a platform-independent Python wheel. This makes a native Python ARM64 dependency stack plausible, but a separate native ARM64 venv and the full adapter have not been tested. Keep the working x64 environment until that test is available.

PyPI publishes `pywin32` 312 for CPython 3.11 Windows ARM64, and `comtypes` is pure Python. This supports a plausible native ARM64 Python dependency stack, but the full backend's native ARM64 environment has not been installed or tested. Keep the current working x64 Python environment. Before production packaging, verify a native ARM64 Python environment and test UIA using the same Aster adapter. No additional runtime is needed for the current development slice.

## Adapter and security boundary

1. Register typed UIA launch, observe, and exact-text preparation tools only while the authenticated user's local Notepad grant is active.
2. Restrict the feature to development/test and loopback. Reject elevated FastAPI processes. Store the device grant in PostgreSQL under the existing RLS policy.
3. Launch only `notepad.exe`, and bind to a new window handle observed after launch. Bind further to the process, editor runtime ID, and selected tab identity. Reject pre-existing or reused targets.
4. Show the exact target and text in Aster's approval card. Recheck the active grant, blank document, target identity, selected tab, foreground window, and editor focus immediately before typing.
5. Read back the exact UIA value. Never save, overwrite, delete, or automatically retry a write whose result is unclear.
6. Ctrl+Alt+F12 clears local target bindings and deactivates subsequent adapter operations. Cancellation is checked at action boundaries. A synchronous UIA/COM call already in progress cannot be interrupted by the hotkey or HTTP cancellation request.
7. Device control never evaluates model-generated scripts, shell commands, paths, arbitrary process names, or executable arguments.

## Adoption checkpoints

- Keep the current orchestrator authoritative for the 7A slice.
- Evaluate LangGraph later only if multi-application branching, persistent checkpoints, restart recovery, or human takeover/resume adds measurable complexity. Compare action safety, recovery, latency, token use, security, and maintenance against Aster's custom loop.
- Preserve PostgreSQL approval records, user isolation, idempotency and duplicate prevention regardless of orchestration framework.

## Verification performed this session

- Confirmed the native Windows host architecture through `IsWow64Process2`; the host reports ARM64. The backend Python executable is x64, so this is a check of the existing x64 Python path on the ARM64 host rather than native ARM64 Python.
- Confirmed `pywinauto` and `comtypes` import and ran a Windows COM test that observed the executor thread in an MTA apartment.
- Backend Ruff checks and formatting passed. The complete backend suite passed 148 tests; 2 isolated PostgreSQL tests were skipped because the isolated test database URL is not configured in this session.
- Dart formatting, Flutter analysis, all 29 Flutter tests, and the production Web build passed.
- UI Automation adapter behavior was tested using fakes. No live Notepad was opened or changed during this session. Live multi-window, multi-tab, exact-text approval, readback, and application-launch checks remain pending user permission.
- WinApp CLI is not installed and was not added to the runtime. Its current release and documented UIA capabilities were reviewed from the official repository.

## References

- [Microsoft UI Automation overview](https://learn.microsoft.com/en-us/windows/win32/winauto/uiauto-uiautomationoverview)
- [Microsoft UI Automation threading guidance](https://learn.microsoft.com/en-us/windows/win32/winauto/uiauto-threading)
- [pywinauto project and license](https://github.com/pywinauto/pywinauto), [PyPI package metadata](https://pypi.org/project/pywinauto/), and [release history](https://github.com/pywinauto/pywinauto/releases)
- [pywin32 Windows ARM64 wheel metadata](https://pypi.org/project/pywin32/) and [build architecture notes](https://github.com/mhammond/pywin32/blob/main/setup.py)
- [comtypes package metadata](https://pypi.org/project/comtypes/)
- [Python UIAutomation package metadata](https://pypi.org/project/uiautomation/)
- [FlaUI source and license](https://github.com/FlaUI/FlaUI), [UIA3 target frameworks](https://github.com/FlaUI/FlaUI/blob/main/src/FlaUI.UIA3/FlaUI.UIA3.csproj), and [.NET support on Arm Windows](https://learn.microsoft.com/en-us/dotnet/core/install/windows#arm-based-windows-pcs)
- [WinApp CLI source and license](https://github.com/microsoft/WinAppCli), [current releases](https://github.com/microsoft/WinAppCli/releases), and [UI Automation commands](https://learn.microsoft.com/en-us/windows/apps/dev-tools/winapp-cli/ui-automation)
- [LangGraph source and license](https://github.com/langchain-ai/langgraph)
