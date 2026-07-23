<h1 align="center">Agentic Process Analyst</h1>

<p align="center">
  A desktop process mining workbench that turns event logs into clear process maps
  and answers questions about bottlenecks, rework, and improvement opportunities.
</p>

<p align="center">
  <strong>
    <a href="https://github.com/ghksdl6025/agenti_process_ai/releases/download/v0.5.3-preview/AgenticProcessAnalyst-Setup-0.5.3.exe">
      Download for Windows
    </a>
  </strong>
  &nbsp; | &nbsp;
  <a href="https://github.com/ghksdl6025/agenti_process_ai/releases">All releases</a>
</p>

## What it does

Import a CSV or Excel event log and explore how work actually moves through
the process. You can inspect the process map and individual cases without an
AI key. Add your own OpenAI API key when you want to ask questions in plain
language.

| Feature | What you get |
| --- | --- |
| Process map | See activities, paths, frequency, and waiting time |
| Cases and variants | Compare common routes and investigate unusual cases |
| AI process analyst | Ask what is slow, repeated, risky, or worth improving |
| Process documents | Add PDF, Markdown, or text policies for grounded answers |

## App

![Agentic Process Analyst](assets/agent-workspace.png)

## How to use

1. Open the app and import a `.csv` or `.xlsx` event log.
2. Confirm which columns contain the case ID, activity, and timestamp.
3. Explore the process map, statistics, and cases.
4. Open **Settings** and add your own OpenAI API key to use the AI analyst.

The app works without an API key for normal process exploration. AI features
are optional.

## Download notes

The current preview supports Windows x64. It is not code-signed yet, so
Windows may show a SmartScreen warning. A matching `.sha256` checksum is
included on the [release page](https://github.com/ghksdl6025/agenti_process_ai/releases/tag/v0.5.3-preview).

Your event logs, settings, and generated files stay on your computer. The app
does not include an API key and does not perform real ERP, email, database, or
RPA actions.

<details>
<summary><strong>Build from source</strong></summary>

### Requirements

- Python 3.14
- Node.js 22

### Build and test

```bash
git clone https://github.com/ghksdl6025/agenti_process_ai.git
cd agenti_process_ai
python -m pip install -r requirements-dev.txt
python -m pytest
```

```bash
cd frontend
npm install
npm run build
```

Create the Windows installer:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/build_windows_app.ps1
```

</details>

## License

Agentic Process Analyst is available under the [MIT License](LICENSE).
See [Privacy](PRIVACY.md) and [Security](SECURITY.md) for more information.
