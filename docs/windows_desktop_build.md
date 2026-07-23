# Windows Desktop Build

The Windows package reuses the existing Vite frontend, FastAPI app, and MCP
server. A pywebview window hosts the local frontend. Closing the window stops
both local servers.

## Build

From the repository root:

    powershell -ExecutionPolicy Bypass -File scripts/build_windows_app.ps1

The script installs desktop dependencies, builds the frontend, and creates:

    dist/AgenticProcessAnalyst/AgenticProcessAnalyst.exe

If Inno Setup 6 is installed, it also creates:

    dist/installer/AgenticProcessAnalyst-Setup-0.5.3.exe

Use -SkipInstall for repeat builds and -SkipInstaller when only the runnable
folder is needed.

The build excludes optional cloud, voice, scientific, and remote-sandbox
integrations that are not used by the desktop product. The current release
bundle keeps pandas DFG/variant analysis, Matplotlib PNG export, MCP,
OpenAI Agents, FastAPI, and pywebview.

## Code Signing

Public builds must use a certificate trusted by Windows. A self-signed
certificate is only suitable for local testing.

1. Install the Windows SDK SignTool.
2. Install an RSA code-signing certificate in the current user's certificate
   store.
3. Find its thumbprint:

       Get-ChildItem Cert:\CurrentUser\My -CodeSigningCert

4. Build and require a verified signature:

       $env:PROCESS_APP_SIGNING_CERT_SHA1="CERTIFICATE_THUMBPRINT"
       powershell -ExecutionPolicy Bypass -File scripts/build_windows_app.ps1 -RequireSigning

The script signs and verifies both `AgenticProcessAnalyst.exe` and the final
installer with SHA-256 and an RFC 3161 timestamp. It also writes a `.sha256`
checksum file beside the installer. Without SignTool and a certificate, the
script clearly labels the result as an unsigned preview; `-RequireSigning`
fails instead.

Recommended public signing paths are Microsoft Store MSIX signing, Azure
Artifact Signing, a CA-issued OV certificate, or SignPath Foundation for an
eligible open-source project.

## Runtime Data

User uploads, settings, caches, runs, and logs are stored under:

    %LOCALAPPDATA%/AgenticProcessAnalyst

The OpenAI key is not bundled. It is entered in Settings and encrypted with
Windows DPAPI for the current Windows user.

## Distribution Notes

The v0.5 build is Windows x64 and local-only. Publish the signed Setup
executable and its `.sha256` file as GitHub Release assets on a prerelease such
as `v0.5.3-preview`. Before publishing, select a project license, document
sample-data redistribution rights, pin dependencies, and test installation,
first launch, import, map, agent configuration, and uninstall on a clean
Windows machine with the WebView2 runtime available.

Packaging prevents normal users from seeing the source tree, but it is not a
cryptographic source-code protection boundary.
