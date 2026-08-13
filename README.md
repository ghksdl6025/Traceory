<p align="center">
  <img src="src/resources/traceory-icon.png" alt="Traceory logo" width="180">
</p>

<h1 align="center">🧭 Traceory</h1>

<p align="center">
  See how work moves through CSV and Excel files.
  <br>
  Find delays, repeated steps, and the records behind them.
</p>

## 0.7.1 Preview

> **Public preview:** Try Traceory with real data, but do not use it as a production service yet. Report unclear workflows, incorrect results, and  installation problems through [GitHub Issues](https://github.com/ghksdl6025/Traceory/issues).

- Uses one consistent Home, Process, and Files & data workspace.
- Resumes the last analysis, or starts with a work file or sample data.
- Connects each problem to affected work items, exact source rows, and the next useful action.

<p align="center">
  <img alt="Windows" src="https://img.shields.io/badge/Windows-x64-2f80ed?style=flat-square">
  <img alt="Release" src="https://img.shields.io/badge/release-v0.7.1_preview-39b98a?style=flat-square">
  <img alt="License" src="https://img.shields.io/badge/license-MIT-f28b66?style=flat-square">
</p>

<p align="center">
  <strong>
    <a href="https://github.com/ghksdl6025/Traceory/releases/download/v0.7.1/Traceory-Setup-0.7.1.exe">
      🪟 Download for Windows
    </a>
  </strong>
  &nbsp; | &nbsp;
  <a href="https://github.com/ghksdl6025/Traceory/releases/download/v0.7.1/Traceory-Setup-0.7.1.exe.sha256">SHA-256</a>
  &nbsp; | &nbsp;
  <a href="https://github.com/ghksdl6025/Traceory/releases">All releases</a>
</p>

## ✨ What it does

Import the CSV or Excel file you already use to manage work. Traceory checks how the file is organized, shows the first problem worth reviewing, and connects it to the affected work items and source rows. No ERP or process-mining training required.

Traceory plans a read-only analysis, collects deterministic evidence, and then
checks the answer against that evidence. Answers are marked as grounded,
degraded, or insufficient when the available evidence cannot support a useful
conclusion. Event-log facts, internal documents, selected Process Story
evidence, safe custom analysis, and external web context remain separate.

| View | Use it to |
| --- | --- |
| 🏠 Home | Check what Traceory read and open the first problem |
| 🗺️ Process | Review problems, evidence, and practical next steps |
| 📄 Files & data | Check file coverage, column matching, and data quality |
| 📊 More tools | Open advanced maps, measures, work items, and saved results |
| 💬 Ask Traceory | Ask optional AI follow-up questions about the current evidence |

## 🎬 See it in action

<p align="center">
  <img src="src/resources/traceory-demo.gif" alt="Import a work file, review a process signal, and trace it to source evidence" width="900">
</p>

<details>
<summary><strong>More screenshots</strong></summary>

### Start a new analysis

<img src="src/resources/traceory-import.png" alt="Traceory work-file import screen">

### Review the first problem

<img src="src/resources/traceory-process-map.png" alt="Traceory Process screen with a selected wait, evidence, and finding actions">

### Trace the problem to an exact source row

<img src="src/resources/traceory-agent-answer.png" alt="Traceory source-row evidence with the original work-file values">

</details>

## 🚀 Getting started

1. Download and install Traceory for Windows.
2. Choose a language and whether to use optional AI.
3. Import a `.csv` or `.xlsx` work file, or start with the sample.
4. Confirm which columns identify the work item, what happened, and when it happened.
5. Use **Home** to check the file summary and open the first problem.
6. Use **Process** to review the evidence, affected work items, and source rows.
7. Open **More tools** only when you need the full map, measures, or saved results.

Create an [OpenAI API key](https://platform.openai.com/api-keys) and add it in **Settings**. OpenAI bills API usage separately from ChatGPT.

Choose English or German from the app header. AI answers use the selected language.

Updates can be checked, verified, and installed in the app.

> 💡 **No API key?** File checks, Home, Process, findings, maps, work items, and source rows still work.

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
