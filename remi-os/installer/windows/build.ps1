# Remi OS - Windows build (PyInstaller onedir + Inno Setup 6).
# Pokretanje iz bilo kog direktorijuma:
#   powershell -ExecutionPolicy Bypass -File installer\windows\build.ps1
# Opcije:
#   -SkipFetch  -SkipInno  -SkipVenv  -LlamaBackend cpu|vulkan|cuda  -ISCC <putanja do ISCC.exe>
param(
    [switch]$SkipFetch,
    [switch]$SkipInno,
    [switch]$SkipVenv,
    [ValidateSet("cpu", "vulkan", "cuda")]
    [string]$LlamaBackend = "cpu",
    [string]$ISCC = ""
)

$ErrorActionPreference = "Stop"

$Here = Split-Path -Parent $MyInvocation.MyCommand.Path
$AppDir = (Resolve-Path (Join-Path $Here "..\..")).Path
$Packaging = Join-Path $AppDir "packaging"
$Venv = Join-Path $AppDir ".venv-win"
$Py = Join-Path $Venv "Scripts\python.exe"

Write-Host "== Remi OS build =="
Write-Host "App: $AppDir"
Write-Host "Llama backend: $LlamaBackend"

if (-not $SkipVenv) {
    if (-not (Test-Path $Py)) {
        Write-Host "Pravim venv: $Venv"
        & python -m venv $Venv
    }
    & $Py -m pip install --upgrade pip
    # Base + STT/TTS (faster-whisper, piper-tts, onnxruntime, ctranslate2) + dev (pytest) + pyinstaller
    & $Py -m pip install -e "$AppDir[stt,tts,dev]" pyinstaller
}

if (-not $SkipFetch) {
    Write-Host "Preuzimam eksterne alate (llama-server, ffmpeg, glas)..."
    & $Py (Join-Path $Packaging "fetch_assets.py") --platform windows
    if ($LASTEXITCODE -ne 0) { throw "fetch_assets.py nije uspeo" }
}

Write-Host "PyInstaller..."
Push-Location $AppDir
try {
    & $Py -m PyInstaller --noconfirm --clean (Join-Path $Here "remios.spec") `
        --distpath (Join-Path $AppDir "dist") `
        --workpath (Join-Path $AppDir "build\pyi")
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller nije uspeo" }
} finally {
    Pop-Location
}

$DistApp = Join-Path $AppDir "dist\RemiOS"
$Bin = Join-Path $DistApp "bin"
New-Item -ItemType Directory -Force -Path $Bin | Out-Null

$Assets = Join-Path $Packaging "assets\windows"

# ffmpeg.exe -> dist\RemiOS\bin
$Ffmpeg = Join-Path $Assets "ffmpeg\ffmpeg.exe"
if (Test-Path $Ffmpeg) {
    Copy-Item $Ffmpeg $Bin -Force
    Write-Host "ffmpeg -> bin"
} else {
    Write-Warning "Nedostaje $Ffmpeg (pokreni fetch_assets.py bez -SkipFetch). TTS resample/decode nece raditi bez njega."
}

# llama-server + dll-ovi -> dist\RemiOS\bin
$Llama = Join-Path $Assets ("llama\" + $LlamaBackend)
if (Test-Path $Llama) {
    Copy-Item (Join-Path $Llama "*") $Bin -Recurse -Force
    Write-Host "llama-server ($LlamaBackend) -> bin"
} else {
    Write-Warning "Nedostaje $Llama. Ugrađeni LLM backend nece raditi bez llama-server.exe (moze Ollama/LM Studio/remote)."
}

# Piper glas -> dist\RemiOS\voices\piper (runtime ga kopira u %LOCALAPPDATA%\RemiOS\voices\piper)
$VoiceSrc = Join-Path $Assets "voices\piper"
if (Test-Path $VoiceSrc) {
    $VoiceDst = Join-Path $DistApp "voices\piper"
    New-Item -ItemType Directory -Force -Path $VoiceDst | Out-Null
    Copy-Item (Join-Path $VoiceSrc "*") $VoiceDst -Force
    Write-Host "Piper glas -> voices\piper"
} else {
    Write-Warning "Nedostaje $VoiceSrc (Piper glas)."
}

if (-not $SkipInno) {
    if (-not $ISCC) {
        $Candidates = @(
            (Join-Path ${env:ProgramFiles(x86)} "Inno Setup 6\ISCC.exe"),
            (Join-Path $env:ProgramFiles "Inno Setup 6\ISCC.exe")
        )
        foreach ($c in $Candidates) {
            if ($c -and (Test-Path $c)) { $ISCC = $c; break }
        }
    }
    if (-not $ISCC) { $ISCC = "ISCC.exe" }
    $IsccCmd = Get-Command $ISCC -ErrorAction SilentlyContinue
    if (-not $IsccCmd) {
        throw "Inno Setup 6 (ISCC.exe) nije nadjen. Instaliraj Inno Setup 6 ili pokreni sa -SkipInno."
    }
    Write-Host "Inno Setup..."
    & $IsccCmd.Source (Join-Path $Here "remios.iss")
    if ($LASTEXITCODE -ne 0) { throw "Inno Setup nije uspeo" }
    Write-Host ""
    Write-Host "Instalater: $(Join-Path $AppDir 'dist-installer\RemiOS-Setup.exe')"
} else {
    Write-Host "Preskocen Inno (-SkipInno). App je u: $DistApp"
}
