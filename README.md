# Agentic Process Analyst

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

A local Windows application that turns event logs into process maps and lets
you ask an AI process analyst questions in plain language.

## Download

Download the latest Windows preview from
[GitHub Releases](https://github.com/ghksdl6025/agenti_process_ai/releases).

The current preview is unsigned, so Windows may show a security warning.
Verify the downloaded installer with the accompanying `.sha256` file.

## What You Can Do

- Import CSV or XLSX event logs.
- Confirm which columns represent case, activity, timestamp, and resource.
- Explore process maps, variants, durations, and cases.
- Ask questions about bottlenecks, rework, and improvement opportunities.
- Attach text-based PDF, Markdown, or text policies and SOPs.

Basic process analysis works without an API key. AI features require your own
OpenAI API key, entered in Settings and stored locally using Windows encryption.

## Quick Start

1. Install and open Agentic Process Analyst.
2. Import an event log.
3. Confirm the detected columns.
4. Explore Overview and Cases.
5. Add an API key in Settings when you want to use the Agent.

Two example logs are included for development and evaluation:

- `data/sample_log2.csv`
- `data/sample_log3.csv`

## Safety And Privacy

- Uploaded logs, generated files, settings, and caches remain on the local PC.
- API keys are not included in the application or repository.
- AI requests send only the evidence needed for the requested analysis.
- Approved actions are simulations only. The app does not update ERP systems,
  send emails, write business databases, or run production RPA.

See [PRIVACY.md](PRIVACY.md) and [SECURITY.md](SECURITY.md).

## Development

Backend:

```bash
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements-dev.txt
python -m uvicorn process_app.main:app --reload
```

Frontend:

```bash
cd frontend
npm install
npm run dev
```

Tests:

```bash
python -m pytest
cd frontend
npm run build
```

Windows installer:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/build_windows_app.ps1
```

## License

Released under the [MIT License](LICENSE).
