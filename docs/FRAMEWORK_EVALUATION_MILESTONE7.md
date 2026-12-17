# Milestone 7 technology and framework evaluation

Reviewed 17 December 2026 for the Windows Notepad vertical slice.

## Architecture decision

Keep Gemini function calling and Aster's custom orchestrator. It already performs dynamic tool selection, task orchestration, permissions, approvals, event persistence, cancellation checks, and verification. Keep FastAPI, Flutter, Supabase, PostgreSQL, and the existing safety systems. The Windows adapter is independent of the orchestration implementation and is registered through Aster's existing typed tool registry.

Do not add LangGraph in Milestone 7A. It would add graph state beside Aster's durable task and approval records without solving a demonstrated need in the Notepad workflow. Reconsider only for complex multi-application workflows, restart checkpoints, recovery, human takeover/resume, and dynamic replanning that measurably strain the current engine. Any future graph must delegate approval, permissions, duplicate safeguards, action execution, and authoritative task state to Aster. Graph replay must never repeat a consequential action.

## Windows UI control options

| Option | Licensing and compatibility | Tradeoff and decision |
| --- | --- | --- |
| Windows UI Automation APIs | Built into Windows and exposed to clients through COM. Windows ARM64 is the native target. | Lowest-level supported semantic API. Direct COM plumbing would add custom interop and control-pattern code to the Python backend. Use it underneath a small adapter, accessed through a maintained library. |
| `pywinauto` UIA backend | BSD-3-Clause. Stable `pywinauto` 0.6.9 is the tested release. A newer 1.0.0b1 prerelease appeared in October 2026 with a broad refactor and additional platform backends, so it is not adopted until the Windows UIA path is validated against a stable release. The runtime wheel is pure Python. Its Windows interop stack uses `pywin32`, `comtypes`, and `six`. PyPI publishes `pywin32` 312 for CPython 3.11 Windows ARM64, and `comtypes` is pure Python. | Best fit for the current FastAPI Python process and Notepad. Install as the optional `windows-computer-use` extra. Run in the interactive, non-elevated signed-in Windows session. The project's current venv is x64-emulated, so native Python ARM64 execution remains a separate verification item. |
| Python `uiautomation` | Apache-2.0, pure Python, with `comtypes`. Its published package page lists x86/x64 support, not ARM64, and its latest release is older than current `pywinauto` source activity. | Viable semantic UIA wrapper but less suitable for the Snapdragon target without ARM64 confirmation. Do not add a second runtime UIA library. |
| FlaUI | MIT-licensed .NET UI Automation library with recent project activity. | Technically capable, but Aster would need a .NET worker or Python/.NET bridge, another deployment and IPC boundary, and duplicate interop packaging. Revisit if Python UIA support blocks a required app. |
| Microsoft WinApp CLI | MIT-licensed. Release 0.8.0 (November 2026) includes x64 and ARM64 binaries. Its `winapp ui` commands inspect and interact with UIA elements. The project is actively developed. | Useful optional developer inspection tool. Keep it out of the backend runtime and do not let the model invoke the CLI. |
| PyAutoGUI / coordinate automation | BSD-3-Clause; coordinate control is independent of UIA semantics and has a wider effect on the desktop. | Defer. It is unnecessary for Notepad and would complicate focus, display scaling, and target isolation. |

## ARM64 and host evidence

The laptop is Snapdragon X / Windows ARM64. The current backend venv is CPython 3.11.15 x64 under emulation. `pywinauto` 0.6.9, `pywin32`, and `comtypes` import successfully in this environment. Previous host checks opened two separate Notepad windows and inspected Notepad through UIA. These checks confirm that the current x64-emulated backend can use Windows UIA on this ARM64 laptop. They do not establish native ARM64 Python execution or Aster's approved text-entry workflow. That workflow remains subject to manual acceptance through the running Aster application.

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

## References

- [Microsoft UI Automation overview](https://learn.microsoft.com/en-us/windows/win32/winauto/uiauto-uiautomationoverview)
- [pywinauto project and license](https://github.com/pywinauto/pywinauto), [PyPI package metadata](https://pypi.org/project/pywinauto/), and [release history](https://github.com/pywinauto/pywinauto/releases)
- [pywin32 Windows ARM64 wheel metadata](https://pypi.org/project/pywin32/)
- [comtypes package metadata](https://pypi.org/project/comtypes/)
- [Python UIAutomation package metadata](https://pypi.org/project/uiautomation/)
- [FlaUI source and license](https://github.com/FlaUI/FlaUI)
- [WinApp CLI source and license](https://github.com/microsoft/WinAppCli), [ARM64 releases](https://github.com/microsoft/WinAppCli/releases), and [UI Automation commands](https://learn.microsoft.com/en-us/windows/apps/dev-tools/winapp-cli/ui-automation)
- [LangGraph source and license](https://github.com/langchain-ai/langgraph)
