param(
    [switch]$SkipInstall,
    [switch]$SkipInstaller,
    [switch]$RequireSigning,
    [string]$SigningCertificateThumbprint = $env:PROCESS_APP_SIGNING_CERT_SHA1,
    [string]$TimestampUrl = "http://timestamp.digicert.com"
)

$ErrorActionPreference = "Stop"
$repoRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$python = Join-Path $repoRoot ".venv\Scripts\python.exe"
$versionFile = Join-Path $repoRoot "src\process_app\version.py"
$version = [regex]::Match((Get-Content -Raw $versionFile), '__version__\s*=\s*"([^"]+)"').Groups[1].Value
if (-not $version) {
    throw "Could not read the application version from $versionFile."
}

function Assert-NativeSuccess([string]$Step) {
    if ($LASTEXITCODE -ne 0) {
        throw "$Step failed with exit code $LASTEXITCODE."
    }
}

function Find-SignTool {
    $command = Get-Command signtool.exe -ErrorAction SilentlyContinue
    if ($command) {
        return $command.Source
    }

    $kitsRoot = Join-Path ${env:ProgramFiles(x86)} "Windows Kits\10\bin"
    if (Test-Path $kitsRoot) {
        return Get-ChildItem $kitsRoot -Recurse -Filter signtool.exe |
            Where-Object { $_.FullName -match "\\x64\\signtool\.exe$" } |
            Sort-Object FullName -Descending |
            Select-Object -First 1 -ExpandProperty FullName
    }

    return $null
}

function Sign-ReleaseFile([string]$Path, [string]$SignTool) {
    & $SignTool sign /sha1 $SigningCertificateThumbprint /fd SHA256 `
        /tr $TimestampUrl /td SHA256 $Path
    Assert-NativeSuccess "Code signing $Path"
    & $SignTool verify /pa /v $Path
    Assert-NativeSuccess "Signature verification $Path"
}

if (-not (Test-Path $python)) {
    throw "Create .venv before building the desktop app."
}

$signTool = Find-SignTool
$signingReady = $SigningCertificateThumbprint -and $signTool
if ($RequireSigning -and -not $signingReady) {
    throw "Release signing requires Windows SDK SignTool and PROCESS_APP_SIGNING_CERT_SHA1."
}

Push-Location $repoRoot
try {
    if (-not $SkipInstall) {
        & $python -m pip install -r requirements-desktop.txt
        Assert-NativeSuccess "Python dependency installation"
        Push-Location src\frontend
        try {
            & npm.cmd ci
            Assert-NativeSuccess "Frontend dependency installation"
        }
        finally {
            Pop-Location
        }
    }

    Push-Location src\frontend
    try {
        & npm.cmd run build:desktop
        Assert-NativeSuccess "Frontend build"
    }
    finally {
        Pop-Location
    }

    & $python -m PyInstaller --noconfirm --clean src\desktop\process-agent.spec
    Assert-NativeSuccess "PyInstaller build"

    $desktopExe = Join-Path $repoRoot "dist\AgenticProcessAnalyst\AgenticProcessAnalyst.exe"
    if ($signingReady) {
        Sign-ReleaseFile $desktopExe $signTool
    }
    else {
        Write-Warning "Unsigned preview build. Install a trusted code-signing certificate and set PROCESS_APP_SIGNING_CERT_SHA1 for public distribution."
    }

    if ($SkipInstaller) {
        Write-Host "Desktop bundle: dist\AgenticProcessAnalyst\AgenticProcessAnalyst.exe"
        exit 0
    }

    $programFilesX86 = [Environment]::GetEnvironmentVariable("ProgramFiles(x86)")
    $iscc = @(
        (Join-Path $env:LOCALAPPDATA "Programs\Inno Setup 6\ISCC.exe"),
        (Join-Path $programFilesX86 "Inno Setup 6\ISCC.exe"),
        (Join-Path $env:ProgramFiles "Inno Setup 6\ISCC.exe")
    ) | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1

    if (-not $iscc) {
        Write-Warning "Inno Setup 6 was not found. The runnable desktop bundle is ready under dist\AgenticProcessAnalyst."
        exit 0
    }

    & $iscc "/DAppVersion=$version" src\desktop\windows-installer.iss
    Assert-NativeSuccess "Inno Setup build"
    $installer = Join-Path $repoRoot "dist\installer\AgenticProcessAnalyst-Setup-$version.exe"
    if ($signingReady) {
        Sign-ReleaseFile $installer $signTool
    }
    $hash = (Get-FileHash $installer -Algorithm SHA256).Hash
    $checksumPath = "$installer.sha256"
    "$hash  $([IO.Path]::GetFileName($installer))" |
        Set-Content -Path $checksumPath -Encoding ascii
    Write-Host "Installer: $installer"
    Write-Host "SHA-256: $checksumPath"
}
finally {
    Pop-Location
}
