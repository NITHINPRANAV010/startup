# Milestone 7 — Computer Use and native applications

Status: 7A implementation, 131 backend tests (2 skipped), all Flutter tests, static analysis, formatting, and the production Web build are verified. The user must still observe Aster operate Notepad on the Windows desktop before 7A is complete. Keep the work on `codex/milestone-7a-computer-use` until that acceptance gate is complete.

## Product objective

Real Computer Use is Aster's current top product priority. Keep Gemini function calling, Aster's custom orchestration loop, FastAPI, Flutter, Supabase/PostgreSQL, task permissions, approvals, and verification. Implement OS-specific device control as an independent adapter behind the existing tool registry. WSL browser isolation is not a prerequisite for Windows UI Automation.

## 7A acceptance workflow

The exact manual command is `Open Notepad and write a short introduction about Aster. Let me review it.` A signed-in user must be able to:

1. Explicitly connect Windows Computer Use from Integrations for up to 15 minutes.
2. Submit the command in Aster. Gemini dynamically selects the registered Notepad capabilities only while the authenticated user's device grant is active.
3. Have Aster launch a new Notepad window. The backend takes a native visible-HWND snapshot before packaged-app activation and waits for one stable new visible Notepad HWND, regardless of the activation manager's returned PID. Packaged Notepad may return a short-lived broker PID while the actual new window is created by a reused Notepad process. The backend resolves the exact new handle directly through UI Automation and requires the UIA process ID to match the process ID reported for that native HWND. Existing handles are excluded even when they share Notepad's process. If multiple new HWNDs appear, stop without selecting one. If window identity is ambiguous, the user can explicitly choose a blank single-tab Notepad document from Integrations. That local selection is owner-bound, one-use, expires after two minutes, and is revalidated before it is bound to the task. The target is bound to user, task, process ID, window handle, editor UIA runtime ID, and selected tab identity.
4. Observe accessibility state, then show an approval card with the exact bound Notepad window and exact proposed text. The draft remains unsaved.
5. After approval, re-check session ownership, cancellation, window identity, selected document, blank content, and focus immediately before text entry.
6. Read the UIA value back and mark success only when it matches the approved text. Return control to the user without saving the file.
7. Keep two pre-existing Notepad windows unchanged. If the target window or tab changes, stop before writing.

## Security and execution boundaries

- Device tools are absent until the authenticated user explicitly connects the local Windows device. The backend enforces the owner-specific PostgreSQL grant, development/test feature flag, loopback request, and tool permission.
- The adapter can launch only the fixed Notepad executable. Its typed tools accept no process name, path, script, shell, PowerShell, or credentials.
- Read and launch operations require the explicit device session. Text entry requires a separate Aster approval bound to the exact target and text.
- The adapter writes only into a blank document from a new Aster-launched window or a blank single-tab document the user explicitly selected once. It never writes into a nonblank document, changes tabs, saves, overwrites, or deletes files. It verifies the result by reading the control value through UIA.
- Manual target selection requires the active, owner-specific local Computer Use session. The backend only lists visible Notepad windows whose exact HWND, process, UIA editor, blank content, and single-document state can be verified. Candidate IDs are short-lived and user-bound. The user must choose a specific window and confirm its one-time use. Selection is cleared when control disconnects or the emergency stop fires. Text entry still requires the separate approval bound to the selected target and exact text.
- FastAPI must run under the signed-in user's interactive, non-elevated Windows token. It is not a service and must not run as Administrator.
- The local emergency stop is Ctrl+Alt+F12. It deactivates the adapter and clears target bindings. Cancellation and emergency stop are checked around UIA operations. A Windows COM call already in progress cannot be interrupted, so the UI and documentation must state that limit.
- If the UIA write outcome cannot be read back, persist `outcome_unknown`; never repeat the write automatically. The unsaved document stays available for user inspection.
- Calendar and synthetic movie booking remain unchanged. Real Gmail sending remains disabled. No screenshot capture is part of 7A.

## Windows technology decision

Use the built-in Microsoft UI Automation API through the optional `pywinauto` package's `uia` backend. Keep it as an independent adapter so another orchestrator can use it later without changing device control. Its exact license, maintenance, dependency, and ARM64 assessment is in [FRAMEWORK_EVALUATION_MILESTONE7.md](FRAMEWORK_EVALUATION_MILESTONE7.md).

On Windows builds where `C:\Windows\System32\notepad.exe` redirects to the packaged Store app, launch Notepad with `IApplicationActivationManager::ActivateApplication` using the installed app's AUMID. The activation manager's returned PID is advisory only. Live diagnostics showed it can return a short-lived PID while Notepad creates the new top-level HWND in an existing Notepad process. Use native `EnumWindows` before/after snapshots to identify exactly one new visible Notepad HWND, independent of that activation PID. UIA's desktop-wide enumeration can lag behind the native window manager, so it is not the primary source for deciding whether a handle is new. Resolve the exact native HWND through UIA and require UIA's PID to match the PID read from that HWND. Verify the accessibility editor and selected-tab identity before binding. A short stability interval and a second native snapshot catch delayed extra windows. If identity is still ambiguous, stop and let the user explicitly select a blank single-tab document through the local recovery UI. The normal path remains automatic and uses a new window. This avoids confusing the activation broker PID with Notepad's UIA process and avoids blindly choosing the first Notepad window.

The host diagnostics showed that packaged Notepad reused one process across several visible top-level Notepad HWNDs. A desktop-wide UIA list exposed those windows after the native window list, and a single HWND exposed two `TabItem` elements after a blank tab was opened. The native HWND snapshot is therefore used for window discovery, while UIA runtime identity and tab selection remain required for document identity and pre-input validation. UIA `WindowOpened` and `StructureChanged` events were evaluated as discovery signals. They can indicate that a window or tree changed, but they do not by themselves prove a task-specific document identity, so the implementation does not use an event as authorization to type.

The direct activation-manager call attempted from the Codex command process returned `E_ACCESSDENIED` at COM object creation, before `ActivateApplication` ran. Token inspection identified that command process as a low-integrity AppContainer. `Get-AppxPackage` was also denied in that same command context. A non-admin, out-of-AppContainer diagnostic created the activation-manager object and successfully activated packaged Notepad. The denial arose in the restricted command environment before Notepad activation was requested. The returned activation PID was transient and differed from the actual Notepad window owner PID. Native snapshots showed the new HWND was owned by PID 5152, and UIA resolved the same HWND and PID. A subsequent activation with one Notepad window already open created a second top-level HWND in that same process. Both windows exposed one selected UIA tab. The live result motivated the current HWND-delta fix. No document text was read or changed during these checks.

The orchestrator records `tool.selected` before permission validation and records `task.executing` immediately before a read/low-risk tool handler. It persists selected tools and their descriptions before execution, then returns to planning after a verified observation. This keeps failures after Gemini tool selection visible in both task state and activity history.

The latest manual failure was after Gemini selected `computer_open_notepad`, with `Windows did not expose one unique new Notepad window for this task`. The packaged app reused a process across multiple top-level windows. The adapter used UIA's desktop enumeration both for its pre-activation baseline and to find a new window. Runtime diagnostics showed native handles became visible before the UIA desktop list caught up, so the baseline and candidate set could be stale or ambiguous. The activation manager also returned a short-lived PID that did not own the new Notepad HWND. The automatic path now uses a native HWND delta regardless of activation PID, a short stable-candidate interval, direct UIA resolution by exact HWND, validation against the HWND's actual PID, and a second native snapshot. If more than one new candidate remains, the user can choose a specific blank single-tab document in Integrations. A backend restart intentionally leaves device control disconnected, so the user must reconnect it in Integrations before retesting.

WinApp CLI may be used locally to inspect controls during development. It is not installed here, is not a runtime dependency, and is not called by the model. Its current public preview has ARM64 releases and an MIT license, but it uses UI Automation and cannot replace native HWND/PID discovery. FlaUI remains a possible future implementation if a separate .NET device worker is justified. Direct COM/UIA calls are an alternative, with substantially more interop code. WSL is not used for local native UIA.

## Install and launch for manual acceptance

In a normal, non-elevated PowerShell session outside the Codex restricted command sandbox, from `C:\Agentic-ai\backend`, install the optional Windows adapter dependency with `uv sync --extra dev --extra windows-computer-use`. Add `ENABLE_WINDOWS_COMPUTER_USE=true` to the existing local `backend/.env` without replacing any values. Keep `APP_ENV=development`, the existing Gemini and Supabase configuration, and the current database URL unchanged. Never copy credentials into source files or logs.

Start FastAPI as the normal signed-in Windows user in an interactive, non-elevated PowerShell window outside the Codex restricted command sandbox. The process must not run as Administrator and must have access to the interactive desktop for native COM activation and UI Automation. For this adapter preview, omit `--reload` so the UI Automation and local emergency-stop listener stay in one process.

```powershell
cd C:\Agentic-ai\backend
.\.venv\Scripts\uvicorn.exe aster_backend.main:app --app-dir src --host 127.0.0.1 --port 8000
```

Start Flutter from another PowerShell window using the command in [the root README](../README.md), with your local Supabase URL and publishable key. The browser origin, including its port, must be present in `CORS_ORIGINS`. For the local port 5218, include `http://localhost:5218` and `http://127.0.0.1:5218`. Connect the device in **Integrations → Windows Computer Use**, review the 15-minute permission dialog, then submit the exact command above in Assistant. If activation is ambiguous, use **Find blank Notepad windows** and explicitly select the intended blank single-tab document. Approve only after checking the bound window and full text. Confirm other documents and tabs are unchanged. Do not save the new draft. Disconnect from Integrations to take over, or use Ctrl+Alt+F12 for a local emergency stop.

The user must personally observe this real workflow before Milestone 7A can be marked complete. Automated tests use injected UIA and agent test doubles and do not replace that manual check.

## Follow-on gates

- Add other Windows applications only with narrow per-application scopes, exact target binding, approvals for writes, and independent verification.
- Reconsider LangGraph only when complex multi-application workflows, persistent checkpoints, and restart recovery demonstrate a measurable benefit. If adopted, place it behind the existing orchestration interface. Aster's PostgreSQL task, approval, permission, cancellation, duplicate-action, and verification records remain authoritative. Graph replay may never repeat a consequential action.
- Public browser navigation remains independently gated by the unresolved Milestone 6E OS egress policy. Do not modify its firewall rules as part of 7A.
- Coordinate input, MCP, screen capture, and local models are outside 7A. Consider them only when a verified application requires them.
- Do not start Milestone 7B until automated checks and the user's manual Notepad acceptance both pass.
