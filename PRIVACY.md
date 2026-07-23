# Privacy Notes

Agentic Process Analyst v0.5 is a local, single-user Windows preview.

## Stored Locally

Uploaded event logs, column mappings, process profiles, cached analysis,
conversation history, run artifacts, and application settings are stored under
`%LOCALAPPDATA%\AgenticProcessAnalyst`. An OpenAI API key entered in Settings
is encrypted for the current Windows user with Windows DPAPI and is not bundled
with the installer.

The application does not include telemetry or an analytics SDK.

## External AI Requests

Basic import, mapping, process maps, statistics, variants, and case filtering
work without an API key. When the user invokes an AI feature, the configured
OpenAI service may receive the user's question, derived process evidence,
process context, and relevant excerpts from documents attached to that log.
Web-evidence follow-up may also send a search objective to that service.

Raw CSV and XLSX event-log files are processed locally and are not uploaded as
files by the standard runtime flow. PDF, Markdown, and text documents attached
to a log are also stored locally; only relevant retrieved excerpts may be sent
to the configured AI provider. Users remain responsible for ensuring that
questions, derived evidence, and document excerpts may be sent to that
provider.

## Deletion

Users can remove saved logs and generated local data in the application.
Uninstalling the program does not necessarily remove user data under
`%LOCALAPPDATA%\AgenticProcessAnalyst`; it may be removed manually when no
longer needed.

This preview has no cloud account, multi-user workspace, or server-side
retention service.
