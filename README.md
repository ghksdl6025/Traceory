<p align="center">
  <img src="src/resources/traceory-icon.png" alt="Traceory logo" width="180">
</p>

<h1 align="center">🧭 Traceory</h1>

<p align="center">
  A friendly process analyst for everyday business files.
  <br>
  Turn scattered CSV and Excel records into one clear workflow.
</p>

## 0.6.5 Preview

> **Public preview:** Traceory is ready for real-world feedback, but it is not
> yet a supported production service. Please report confusing workflows,
> incorrect results, and installation problems through GitHub Issues.

- Faster Process Atlas exploration with reused relationship evidence and one-pass Journey builds.
- Process Story opens first; advanced map, cases, and variants remain on demand.
- Generated Journey logs include a deterministic process summary without requiring AI.

<p align="center">
  <img alt="Windows" src="https://img.shields.io/badge/Windows-x64-2f80ed?style=flat-square">
  <img alt="Release" src="https://img.shields.io/badge/release-v0.6.5_preview-39b98a?style=flat-square">
  <img alt="License" src="https://img.shields.io/badge/license-MIT-f28b66?style=flat-square">
</p>

<p align="center">
  <strong>
    <a href="https://github.com/ghksdl6025/Traceory/releases/download/v0.6.5/Traceory-Setup-0.6.5.exe">
      🪟 Download for Windows
    </a>
  </strong>
  &nbsp; | &nbsp;
  <a href="https://github.com/ghksdl6025/Traceory/releases/download/v0.6.5/Traceory-Setup-0.6.5.exe.sha256">SHA-256</a>
  &nbsp; | &nbsp;
  <a href="https://github.com/ghksdl6025/Traceory/releases">All releases</a>
</p>

## ✨ What can it do?

Traceory is a local desktop app for small teams that manage work across
spreadsheets and exports from everyday tools. It reveals the workflow without
requiring an ERP system or process-mining terminology.

| Explore | Understand |
| --- | --- |
| 🗺️ Process maps | See activities, paths, frequency, and waiting time |
| 🔎 Cases and variants | Compare common routes and inspect unusual cases |
| 💬 AI process analyst | Ask about delays, rework, risk, and improvements |
| 📚 Process documents | Add PDF, Markdown, or text policies for grounded answers |

## 🎬 See it in action

<p align="center">
  <img src="src/resources/traceory-demo.gif" alt="Import a log, explore its process map, and ask Traceory a question" width="900">
</p>

<details>
<summary><strong>More screenshots</strong></summary>

### Confirm your event-log columns

<img src="src/resources/traceory-import.png" alt="Traceory event-log column confirmation">

### Explore the process map

<img src="src/resources/traceory-process-map.png" alt="Traceory process map and inspector">

### Ask the process analyst

<img src="src/resources/traceory-agent-answer.png" alt="Traceory agent answer grounded in the active event log">

</details>

## 🚀 Getting started

1. Download and install the latest Windows release.
2. Import a `.csv` or `.xlsx` event log.
3. Confirm the case ID, activity, and timestamp columns.
4. Explore the map, statistics, variants, and cases.
5. Optionally add your own OpenAI API key and ask the analyst a question.

For AI features, create an [OpenAI API key](https://platform.openai.com/api-keys)
and add it in **Settings**. API usage is billed separately from ChatGPT.

Use the `EN / DE` selector in the app header to switch between English and
German. Agent answers follow the selected language.

Traceory checks GitHub Releases at startup and can download, verify, and install
new versions from inside the desktop app.

> 💡 **No API key?** The process map, statistics, variants, and case explorer still
> work. AI features are optional.

## 🔒 Local by default

Your event logs, settings, and generated files stay on your computer. Traceory
does not ship with an API key and does not perform real ERP, email, database,
or RPA actions.

The preview is collecting feedback and is currently available for Windows x64.
An unsigned preview may
show a Windows SmartScreen warning. Release downloads include a matching
SHA-256 checksum.

## 📄 License

Traceory is available under the [MIT License](LICENSE).
