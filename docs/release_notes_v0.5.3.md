# Agentic Process Analyst v0.5.3 Preview

This is an unsigned Windows x64 preview for local, single-user evaluation.

## Highlights

- Import CSV and XLSX event logs.
- Confirm case, activity, timestamp, and resource column mappings.
- Explore process maps, statistics, variants, and filtered cases locally.
- Ask the process analyst questions using evidence collected from the active log.
- Attach Markdown, text, and text-based PDF policies, SOPs, or SLAs.
- Cache extracted document text, retrieval indexes, and repeated document queries.
- Keep action execution simulation-only.

## Install

1. Download `AgenticProcessAnalyst-Setup-0.5.3.exe`.
2. Verify it against `AgenticProcessAnalyst-Setup-0.5.3.exe.sha256`.
3. Run the installer.
4. Add your own OpenAI API key in Settings only when using AI features.

Basic import, mapping, process maps, statistics, variants, and case filtering
work without an API key.

## Preview Limitations

- The installer is unsigned until a trusted Windows code-signing certificate is configured.
- XLSX import reads the first worksheet.
- Image-only scanned PDFs are not supported because OCR is not included.
- The product is local-only and is not a multi-user or production execution system.
- No real email, ERP, database, or production RPA action is performed.

## Verification

- Backend: 224 passed, 1 skipped
- Frontend production build: passed
- Windows bundle and Inno Setup installer: passed
- Packaged executable startup smoke test: passed
- Installer SHA-256:
  `7E5688D8C400EDC5528476F6BEDDA81E6C00CF1EF71F8721934A8EB7B60D5C33`

## Before Publishing

- Sign the executable and installer for a public non-preview release.
- Test install, first launch, CSV/XLSX import, PDF attachment, and uninstall on a clean Windows machine.

Source code is released under the MIT License.
