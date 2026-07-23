<p align="center">
  <img src="assets/readme-banner.png" alt="A friendly AI process analyst inspecting a process flow" width="900">
</p>

<h1 align="center">✨ Agentic Process Analyst</h1>

<p align="center">
  Turn a messy event log into a process map you can explore, understand, and talk to.
</p>

<p align="center">
  <img alt="Windows" src="https://img.shields.io/badge/Windows-x64-2f80ed?style=flat-square">
  <img alt="Release" src="https://img.shields.io/badge/release-v0.5.3_preview-39b98a?style=flat-square">
  <img alt="License" src="https://img.shields.io/badge/license-MIT-f28b66?style=flat-square">
</p>

<p align="center">
  <strong>
    <a href="https://github.com/ghksdl6025/agenti_process_ai/releases/download/v0.5.3-preview/AgenticProcessAnalyst-Setup-0.5.3.exe">
      📥 Download for Windows
    </a>
  </strong>
  &nbsp; | &nbsp;
  <a href="https://github.com/ghksdl6025/agenti_process_ai/releases">All releases</a>
</p>

## 🌱 What is it?

Agentic Process Analyst is a local desktop app for people who want process
mining answers without learning a query language first.

Drop in a CSV or Excel event log. The app draws the process, shows common and
unusual paths, and helps you find delays and rework. When you connect your own
OpenAI API key, you can simply ask the process questions in everyday language.

| Feature | What you get |
| --- | --- |
| 🗺️ **Process map** | See activities, paths, frequency, and waiting time |
| 🔎 **Cases and variants** | Compare common routes and investigate unusual cases |
| 💬 **AI process analyst** | Ask what is slow, repeated, risky, or worth improving |
| 📄 **Process documents** | Add PDF, Markdown, or text policies for grounded answers |

## 🪟 Take a look

![Agentic Process Analyst](assets/agent-workspace.png)

## 🧭 How to use

1. **Import** a `.csv` or `.xlsx` event log.
2. **Confirm** the case ID, activity, and timestamp columns.
3. **Explore** the process map, statistics, and individual cases.
4. **Ask** the AI analyst what looks slow, repetitive, or unusual.

> **No API key yet? No problem.** Process maps, statistics, variants, and case
> exploration work without one. AI features are optional.

## 📦 Download notes

The current preview supports **Windows x64**. Because it is not code-signed
yet, Windows may show a SmartScreen warning. A matching `.sha256` checksum is
available on the
[release page](https://github.com/ghksdl6025/agenti_process_ai/releases/tag/v0.5.3-preview).

🔒 Your event logs, settings, and generated files stay on your computer. The
app does not include an API key and never performs real ERP, email, database,
or RPA actions.

<details>
<summary><strong>🛠️ Build from source</strong></summary>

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

## 📜 License

Agentic Process Analyst is available under the [MIT License](LICENSE).
See [Privacy](PRIVACY.md) and [Security](SECURITY.md) for more information.
