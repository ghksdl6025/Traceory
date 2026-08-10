<p align="center">
  <img src="src/resources/traceory-icon.png" alt="Traceory logo" width="180">
</p>

<h1 align="center">🧭 Traceory</h1>

<p align="center">
  See how work moves through CSV and Excel files.
  <br>
  Find delays, repeated steps, and the records behind them.
</p>

## 0.6.6 Preview

> **Public preview:** Try Traceory with real data, but do not use it as a production service yet. Report unclear workflows, incorrect results, and  installation problems through [GitHub Issues](https://github.com/ghksdl6025/Traceory/issues).

- Opens large Process Atlas views faster.
- Starts with Process Story. Open the full map, cases, and variants when needed.
- Summarizes Journey logs without AI.

<p align="center">
  <img alt="Windows" src="https://img.shields.io/badge/Windows-x64-2f80ed?style=flat-square">
  <img alt="Release" src="https://img.shields.io/badge/release-v0.6.6_preview-39b98a?style=flat-square">
  <img alt="License" src="https://img.shields.io/badge/license-MIT-f28b66?style=flat-square">
</p>

<p align="center">
  <strong>
    <a href="https://github.com/ghksdl6025/Traceory/releases/download/v0.6.6/Traceory-Setup-0.6.6.exe">
      🪟 Download for Windows
    </a>
  </strong>
  &nbsp; | &nbsp;
  <a href="https://github.com/ghksdl6025/Traceory/releases/download/v0.6.6/Traceory-Setup-0.6.6.exe.sha256">SHA-256</a>
  &nbsp; | &nbsp;
  <a href="https://github.com/ghksdl6025/Traceory/releases">All releases</a>
</p>

## ✨ What it does

Import a CSV or Excel log. Review the process, check unusual waits or repeated steps, and trace each finding to its source rows. No ERP or process-mining training required.

Traceory plans a read-only analysis, collects deterministic evidence, and then
checks the answer against that evidence. Answers are marked as grounded,
degraded, or insufficient when the available evidence cannot support a useful
conclusion. Event-log facts, internal documents, selected Process Story
evidence, safe custom analysis, and external web context remain separate.

| View | Use it to |
| --- | --- |
| 🗺️ Process Story | See the main flow and the signals worth checking |
| 🔎 Cases and source rows | Check affected items and the records behind them |
| 📊 Advanced analysis | Compare paths, frequency, waiting time, and variants |
| 💬 Optional AI | Ask follow-up questions about the current evidence |
| 📚 Process documents | Add PDF, Markdown, or text policies as context |

## 🎬 See it in action

<p align="center">
  <img src="src/resources/traceory-demo.gif" alt="Import a work file, review a process signal, and trace it to source evidence" width="900">
</p>

<details>
<summary><strong>More screenshots</strong></summary>

### Import a file

<img src="src/resources/traceory-import.png" alt="Traceory work-file import screen">

### Review a signal on the map

<img src="src/resources/traceory-process-map.png" alt="Traceory process story with the selected wait highlighted on the map">

### Check the affected item and source row

<img src="src/resources/traceory-agent-answer.png" alt="Traceory affected-item timeline, event attributes, and source row evidence">

</details>

## 🚀 Getting started

1. Download and install Traceory for Windows.
2. Import a `.csv` or `.xlsx` log.
3. Check the case ID, activity, and timestamp columns.
4. Open **Process** and review the signals and map.
5. Select a signal to inspect affected items and source rows.
6. Add an OpenAI API key only if you want AI follow-up.

Create an [OpenAI API key](https://platform.openai.com/api-keys) and add it in **Settings**. OpenAI bills API usage separately from ChatGPT.

Choose English or German from the app header. AI answers use the selected language.

Updates can be checked, verified, and installed in the app.

> 💡 **No API key?** Import, maps, findings, variants, and cases still work.

## Safety and review controls

- Operational actions require human approval and remain simulation-only.
- Approval is stored and decided once; replaying the same decision does not run
  another simulation.
- Tool Proposals are saved for review only. Approval does not generate or
  register code.
- Optional internal custom analysis is read-only, statically validated,
  sandboxed, and admitted as evidence only after all safety checks pass.
- Run artifacts use a canonical index and can be downloaded only by run ID and
  artifact ID. Control files and arbitrary local paths are never exposed.
- Reload a completed run from its run ID in the URL. Approval and proposal IDs
  are not placed in the URL.

The initial analysis calls the planner, evidence collector, and supervisor
directly. One runtime route is then selected, and the final response is either
evidence-grounded or a deterministic approval/proposal control message.

Known limitations: Traceory does not execute production business actions,
persist generated custom tools for later runs, retry unavailable providers, or
provide durable crash recovery. The Windows preview is local-first and may be
unsigned.

## 🔒 Local by default

Logs, settings, and generated files stay on your computer. No API key is
included. No live ERP, email, database, or RPA actions are performed.

Available for Windows x64. The unsigned preview may trigger a Windows SmartScreen warning. Each download includes a matching SHA-256 checksum.

## 💬 Feedback & contact

Trying Traceory with your own data is especially helpful.

- Bugs and feature requests: [GitHub Issues](https://github.com/ghksdl6025/Traceory/issues)
- Questions, feedback, or private contact: [ghksdl6025@gmail.com](mailto:ghksdl6025@gmail.com)

Even a short message about what worked, what was confusing, or where you stopped using Traceory helps.

## 💚 Support Traceory

Built independently for people who work with spreadsheets, not enterprise systems. Found a delay, explained a process, or saved an afternoon? Sponsor the next improvement.

[![Sponsor Traceory](https://img.shields.io/badge/Sponsor-Traceory-ea4aaa?style=for-the-badge&logo=githubsponsors&logoColor=white)](https://github.com/sponsors/ghksdl6025)

## 📄 License

Released under the [MIT License](LICENSE).
