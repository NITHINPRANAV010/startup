# Milestone 7 — Computer Use and native applications

Status: 7A implementation, 131 backend tests (2 skipped), all Flutter tests, static analysis, formatting, and the production Web build are verified. The user must still observe Aster operate Notepad on the Windows desktop before 7A is complete. Keep the work on `codex/milestone-7a-computer-use` until that acceptance gate is complete.

## Product objective

Real Computer Use is Aster's current top product priority. Keep Gemini function calling, Aster's custom orchestration loop, FastAPI, Flutter, Supabase/PostgreSQL, task permissions, approvals, and verification. Implement OS-specific device control as an independent adapter behind the existing tool registry. WSL browser isolation is not a prerequisite for Windows UI Automation.

## 7A acceptance workflow

The exact manual command is `Open Notepad and write a short introduction about Aster. Let me review it.` A signed-in user must be able to:

1. Explicitly connect Windows Computer Use from Integrations for up to 15 minutes.
2. Submit the command in Aster. Gemini dynamically selects the registered Notepad capabilities only while the authenticated user's device grant is active.
3. Have Aster launch a new Notepad window. It must reject an existing window or reused document. The backend binds the target to user, task, process ID, window handle, editor UIA runtime ID, and selected tab identity.
4. Observe accessibility state, then show an approval card with the Aster-opened Notepad window and exact proposed text. The draft remains unsaved.
5. After approval, re-check session ownership, cancellation, window identity, selected document, blank content, and focus immediately before text entry.
6. Read the UIA value back and mark success only when it matches the approved text. Return control to the user without saving the file.
7. Keep two pre-existing Notepad windows unchanged. If the target window or tab changes, stop before writing.

## Security and execution boundaries

- Device tools are absent until the authenticated user explicitly connects the local Windows device. The backend enforces the owner-specific PostgreSQL grant, development/test feature flag, loopback request, and tool permission.
- The adapter can launch only the fixed Notepad executable. Its typed tools accept no process name, path, script, shell, PowerShell, or credentials.
- Read and launch operations require the explicit device session. Text entry requires a separate Aster approval bound to the exact target and text.
- The adapter writes only into a blank, newly launched document. It never saves, overwrites, or deletes files. It verifies the result by reading the control value through UIA.
- FastAPI must run under the signed-in user's interactive, non-elevated Windows token. It is not a service and must not run as Administrator.
- The local emergency stop is Ctrl+Alt+F12. It deactivates the adapter and clears target bindings. Cancellation and emergency stop are checked around UIA operations. A Windows COM call already in progress cannot be interrupted, so the UI and documentation must state that limit.
- If the UIA write outcome cannot be read back, persist `outcome_unknown`; never repeat the write automatically. The unsaved document stays available for user inspection.
- Calendar and synthetic movie booking remain unchanged. Real Gmail sending remains disabled. No screenshot capture is part of 7A.

## Windows technology decision

Use the built-in Microsoft UI Automation API through the optional `pywinauto` package's `uia` backend. Keep it as an independent adapter so another orchestrator can use it later without changing device control. Its exact license, maintenance, dependency, and ARM64 assessment is in [FRAMEWORK_EVALUATION_MILESTONE7.md](FRAMEWORK_EVALUATION_MILESTONE7.md).

On Windows builds where `C:\Windows\System32\notepad.exe` redirects to the packaged Store app, launch Notepad with `IApplicationActivationManager::ActivateApplication` using the installed app's AUMID. Use the returned app-instance process ID and accept only one newly observed UIA window from that process. The existing-window exclusion remains mandatory. If activation or unique-window matching fails, stop without typing. This prevents the shell alias launcher PID from being mistaken for the UIA window process.

The orchestrator records `tool.selected` before permission validation and records `task.executing` immediately before a read/low-risk tool handler. It persists selected tools and their descriptions before execution, then returns to planning after a verified observation. This keeps failures after Gemini tool selection visible in both task state and activity history.

The prior manual failure was after Gemini selected `computer_open_notepad`. PostgreSQL contained Gemini usage and `tool.started` records, and the user's Notepad grant was valid at task creation. The adapter then failed its unique-new-window check because the shell alias launcher process ID did not identify the packaged Notepad UIA window. The old task snapshot also omitted the selected tool because that field was only stored after a handler succeeded. Both defects are covered by regression tests. A backend restart intentionally leaves device control disconnected, so the user must reconnect it in Integrations before retesting.

WinApp CLI may be used locally to inspect controls during development. It is not a runtime dependency and is not called by the model. FlaUI remains a possible future implementation if a separate .NET device worker is justified. Direct COM/UIA calls are an alternative, with substantially more interop code. WSL is not used for local native UIA.

## Install and launch for manual acceptance

In an elevated-free PowerShell session, from `C:\Agentic-ai\backend`, install the optional Windows adapter dependency with `uv sync --extra dev --extra windows-computer-use`. Add `ENABLE_WINDOWS_COMPUTER_USE=true` to the existing local `backend/.env` without replacing any values. Keep `APP_ENV=development`, the existing Gemini and Supabase configuration, and the current database URL unchanged. Never copy credentials into source files or logs.

Start FastAPI as the normal signed-in Windows user in an interactive, non-elevated PowerShell window. For this adapter preview, omit `--reload` so the UI Automation and local emergency-stop listener stay in one process.

```powershell
cd C:\Agentic-ai\backend
.\.venv\Scripts\uvicorn.exe aster_backend.main:app --app-dir src --host 127.0.0.1 --port 8000
```

Start Flutter from another PowerShell window using the command in [the root README](../README.md), with your local Supabase URL and publishable key. Connect the device in **Integrations → Windows Computer Use**, review the 15-minute permission dialog, then submit the exact command above in Assistant. Approve only after checking the target window and full text. The Aster-created window should be separate from any Notepad windows already open. Confirm those existing documents and tabs are unchanged. Do not save the new draft. Disconnect from Integrations to take over, or use Ctrl+Alt+F12 for a local emergency stop.

The user must personally observe this real workflow before Milestone 7A can be marked complete. Automated tests use injected UIA and agent test doubles and do not replace that manual check.

## Follow-on gates

- Add other Windows applications only with narrow per-application scopes, exact target binding, approvals for writes, and independent verification.
- Reconsider LangGraph only when complex multi-application workflows, persistent checkpoints, and restart recovery demonstrate a measurable benefit. If adopted, place it behind the existing orchestration interface. Aster's PostgreSQL task, approval, permission, cancellation, duplicate-action, and verification records remain authoritative. Graph replay may never repeat a consequential action.
- Public browser navigation remains independently gated by the unresolved Milestone 6E OS egress policy. Do not modify its firewall rules as part of 7A.
- Coordinate input, MCP, screen capture, and local models are outside 7A. Consider them only when a verified application requires them.
- Do not start Milestone 7B until automated checks and the user's manual Notepad acceptance both pass.
