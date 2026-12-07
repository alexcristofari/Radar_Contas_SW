param(
    [ValidateSet("wpp", "fb", "all", "watchdog", "autodeploy")]
    [string]$Mode = "wpp"
)

$ErrorActionPreference = "Continue"
$BaseDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$LogDir = Join-Path $BaseDir "dados\logs"
New-Item -ItemType Directory -Path $LogDir -Force | Out-Null

$LogFile = Join-Path $LogDir "radar_$Mode.log"
$OldLogFile = Join-Path $LogDir "radar_$Mode.log.old"

# Rotacao simples: mantem log abaixo de 1 MB
if ((Test-Path $LogFile) -and ((Get-Item $LogFile).Length -gt 1048576)) {
    Move-Item -Path $LogFile -Destination $OldLogFile -Force
}

$PythonExe = "C:\Program Files\Python313\python.exe"
if (-not (Test-Path $PythonExe)) {
    $PythonExe = "python"
}

$StartTs = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
Add-Content -Path $LogFile -Value "[$StartTs] === INICIO mode=$Mode ===" -Encoding UTF8

$env:PYTHONIOENCODING = "utf-8"
$env:PYTHONUTF8 = "1"
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch {}
$OutputEncoding = [System.Text.Encoding]::UTF8

Push-Location $BaseDir
try {
    if ($Mode -eq "watchdog") {
        & $PythonExe (Join-Path $BaseDir "sw_watchdog.py") 2>&1 | ForEach-Object {
            $line = "$_"
            $ts = Get-Date -Format "HH:mm:ss"
            Add-Content -Path $LogFile -Value "[$ts] $line" -Encoding UTF8
        }
    } elseif ($Mode -eq "autodeploy") {
        & $PythonExe (Join-Path $BaseDir "sw_autodeploy.py") --trigger scheduled 2>&1 | ForEach-Object {
            $line = "$_"
            $ts = Get-Date -Format "HH:mm:ss"
            Add-Content -Path $LogFile -Value "[$ts] $line" -Encoding UTF8
        }
    } else {
        & $PythonExe (Join-Path $BaseDir "sw_run.py") --mode $Mode --incremental 2>&1 | ForEach-Object {
            $line = "$_"
            $ts = Get-Date -Format "HH:mm:ss"
            Add-Content -Path $LogFile -Value "[$ts] $line" -Encoding UTF8
        }
    }
    $ExitCode = $LASTEXITCODE
} catch {
    $ts = Get-Date -Format "HH:mm:ss"
    Add-Content -Path $LogFile -Value "[$ts] ERRO_RUNNER: $($_.Exception.Message)" -Encoding UTF8
    $ExitCode = 1
} finally {
    Pop-Location
}

$EndTs = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
Add-Content -Path $LogFile -Value "[$EndTs] === FIM mode=$Mode exit=$ExitCode ===" -Encoding UTF8
exit $ExitCode
