<h1 align="center">Agentic Process Analyst</h1>

<p align="center">
  Turn event logs into process maps and ask an AI process analyst questions in plain language.
</p>

<p align="center">
  <a href="https://github.com/ghksdl6025/agenti_process_ai/releases">
    <img alt="Release" src="https://img.shields.io/github/v/release/ghksdl6025/agenti_process_ai?include_prereleases">
  </a>
  <img alt="Platform" src="https://img.shields.io/badge/platform-Windows%20x64-blue">
  <a href="LICENSE">
    <img alt="License" src="https://img.shields.io/badge/license-MIT-yellow">
  </a>
</p>

## Download

Pre-built Windows installers are available on the
[Releases page](https://github.com/ghksdl6025/agenti_process_ai/releases).
Download the latest installer and run it.

The current preview is unsigned, so Windows may show a security warning.
The matching `.sha256` file is provided for verification.

## Features

| | |
|---|---|
| Event logs | Import CSV or XLSX files and confirm their columns |
| Process analysis | Explore process maps, variants, durations, and cases |
| AI analyst | Ask about bottlenecks, rework, and improvement opportunities |
| Process knowledge | Attach text-based PDF, Markdown, or text policies and SOPs |
| Local-first | Keep logs, generated files, settings, and caches on your PC |
| Simulation-safe | Never execute real ERP, email, database, or RPA actions |

## Interface

![Agentic Process Analyst](assets/agent-workspace.png)

## How To Use

1. Import an event log.
2. Confirm the case, activity, timestamp, and optional resource columns.
3. Explore the process in Overview and Cases.
4. Add your own OpenAI API key in Settings to use the AI analyst.

Basic process analysis works without an API key.

## Build

```bash
git clone https://github.com/ghksdl6025/agenti_process_ai.git
cd agenti_process_ai
python -m pip install -r requirements-dev.txt
```

```bash
cd frontend
npm install
npm run build
cd ..
python -m pytest
```

Create the Windows installer:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/build_windows_app.ps1
```

## Privacy And Security

API keys are not included in the application or repository. AI features use
the key entered by the user. See [PRIVACY.md](PRIVACY.md) and
[SECURITY.md](SECURITY.md).

## License

[MIT](LICENSE)
