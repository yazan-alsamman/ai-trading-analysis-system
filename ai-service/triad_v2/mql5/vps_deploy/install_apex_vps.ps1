<#
.SYNOPSIS
    GOLD APEX v5.06 / v5.07 — Turnkey Windows VPS Live Sidecar Installer & Launcher.

.DESCRIPTION
    Installs and configures `apex-live-service` (read-only MT5 sidecar) on the Windows VPS
    pointing specifically to the isolated GOLD APEX MT5 instance:
        C:\Program Files\GoldApex\terminal64.exe
    WITHOUT interfering in any way with legacy TRIAD (`C:\Program Files\FxPro Markets MT5`).

    Steps performed:
      1. Creates/updates an isolated Python 3.12+ virtual environment under `$InstallDir\.venv`.
      2. Installs `ai-service` + `MetaTrader5` read-only bridge.
      3. Generates `apex_vps\.env` pointing to `https://triad.blog`, your scoped `apex:write`
         API key, and `MT5_TERMINAL_PATH=C:\Program Files\GoldApex\terminal64.exe`.
      4. Runs a safe `--mock-mt5 --once` connectivity smoke test against `https://triad.blog`.
      5. Runs a live read-only MT5 `--once` verification against `GoldApex\terminal64.exe`.
      6. Optionally registers an auto-start Windows Scheduled Task (`GOLD_APEX_VPS_Sidecar`)
         so the sidecar survives VPS reboots and restarts automatically on any crash.

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File .\install_apex_vps.ps1 `
        -AiServiceSource "C:\apex-live\ai-trading-analysis-system\ai-service" `
        -ApiKey "tk_xxxxxxxx_yyyyyyyyyyyyyyyyyyyy" `
        -RegisterScheduledTask
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $false)]
    [string]$AiServiceSource = "C:\apex-live\ai-service",

    [Parameter(Mandatory = $false)]
    [string]$BackendUrl = "https://triad.blog",

    [Parameter(Mandatory = $false)]
    [string]$ApiKey = "",

    [Parameter(Mandatory = $false)]
    [string]$Mt5TerminalPath = "C:\Program Files\GoldApex\terminal64.exe",

    [Parameter(Mandatory = $false)]
    [string]$ActiveSymbols = "XAUUSD",

    [Parameter(Mandatory = $false)]
    [string]$OutboxPath = "C:\apex-live\state\apex_outbox.jsonl",

    [Parameter(Mandatory = $false)]
    [string]$DecisionLogPath = (Join-Path $env:APPDATA "MetaQuotes\Terminal\Common\Files\triad_v2_decisions.jsonl"),

    [Parameter(Mandatory = $false)]
    [switch]$SkipMockTest,

    [Parameter(Mandatory = $false)]
    [switch]$RegisterScheduledTask
)

$ErrorActionPreference = "Stop"

Write-Host "========================================================================" -ForegroundColor Cyan
Write-Host "  GOLD APEX v5.06 / v5.07 — Windows VPS Live Sidecar Installer" -ForegroundColor Cyan
Write-Host "  Read-Only MT5 Bridge -> $BackendUrl (Web + Mobile + Personal Telegram)" -ForegroundColor Cyan
Write-Host "========================================================================" -ForegroundColor Cyan

# 1. Validate ai-service directory
if (-not (Test-Path (Join-Path $AiServiceSource "apex_vps\run_apex_vps.py"))) {
    Write-Error "Cannot find apex_vps\run_apex_vps.py inside '$AiServiceSource'. Pass -AiServiceSource pointing to the ai-service folder."
}

# 2. Validate isolated GoldApex MT5 terminal path (never touches TRIAD's FxPro Markets MT5!)
if (-not (Test-Path $Mt5TerminalPath)) {
    Write-Warning "MT5 terminal not found at '$Mt5TerminalPath'. Verify your isolated GoldApex MT5 path before live launch."
} else {
    Write-Host "[OK] Isolated GoldApex MT5 found: $Mt5TerminalPath" -ForegroundColor Green
}

# 3. Prompt securely for apex:write API key if not supplied via parameter
if ([string]::IsNullOrWhiteSpace($ApiKey)) {
    $ApiKey = Read-Host "Enter your Admin 'apex:write' API Key (from $BackendUrl/settings#api-keys or POST $BackendUrl/api/v1/me/api-keys)"
}
$ApiKey = $ApiKey.Trim()
if ([string]::IsNullOrWhiteSpace($ApiKey)) {
    Write-Error "APEX_API_KEY cannot be empty."
}

# 4. Find Python 3.12+ (matches ai-service/pyproject.toml requires-python >=3.12)
$pyCmd = $null
foreach ($cand in @("py -3.12", "python", "py -3.13")) {
    try {
        $ver = Invoke-Expression "$cand --version" 2>$null
        if ($ver -match "Python 3\.(12|13)") {
            $pyCmd = $cand
            Write-Host "[OK] Using $ver ($cand)" -ForegroundColor Green
            break
        }
    } catch {}
}
if (-not $pyCmd) {
    Write-Error "Python 3.12+ not found. Install Python 3.12 (64-bit) from python.org first (side-by-side with 3.11 is fine)."
}

# 5. Create/Update virtual environment & install dependencies
Push-Location $AiServiceSource
try {
    $venvPy = Join-Path $AiServiceSource ".venv\Scripts\python.exe"
    $venvPip = Join-Path $AiServiceSource ".venv\Scripts\pip.exe"
    if (-not (Test-Path $venvPy)) {
        Write-Host "[STEP] Creating Python venv under $AiServiceSource\.venv ..." -ForegroundColor Yellow
        Invoke-Expression "$pyCmd -m venv .venv"
    }
    Write-Host "[STEP] Installing ai-service + MetaTrader5 read-only bridge ..." -ForegroundColor Yellow
    & $venvPy -m pip install --upgrade pip
    & $venvPy -m pip install -e . MetaTrader5

    # 6. Write apex_vps\.env cleanly (no quotes around paths so start_apex_vps.bat parses cleanly!)
    $outboxDir = Split-Path -Parent $OutboxPath
    if ($outboxDir -and -not (Test-Path $outboxDir)) {
        New-Item -ItemType Directory -Path $outboxDir -Force | Out-Null
    }
    $envFile = Join-Path $AiServiceSource "apex_vps\.env"
    $envContent = @(
        "# Auto-generated by install_apex_vps.ps1 on $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')",
        "APEX_BACKEND_URL=$BackendUrl",
        "APEX_API_KEY=$ApiKey",
        "APEX_ACTIVE_SYMBOLS=$ActiveSymbols",
        "MT5_TERMINAL_PATH=$Mt5TerminalPath",
        "MT5_SERVER_TZ=Europe/Athens",
        "APEX_SIGNAL_SOURCE=ea_decision_log",
        "APEX_DECISION_LOG_PATH=$DecisionLogPath",
        "APEX_OUTBOX_PATH=$OutboxPath",
        "APEX_LOG_LEVEL=INFO"
    ) -join "`r`n"
    [System.IO.File]::WriteAllText($envFile, $envContent + "`r`n", (New-Object System.Text.UTF8Encoding $false))
    Write-Host "[OK] Wrote $envFile" -ForegroundColor Green

    # Export into current process for immediate smoke tests
    $env:APEX_BACKEND_URL = $BackendUrl
    $env:APEX_API_KEY = $ApiKey
    $env:APEX_ACTIVE_SYMBOLS = $ActiveSymbols
    $env:MT5_TERMINAL_PATH = $Mt5TerminalPath
    $env:MT5_SERVER_TZ = "Europe/Athens"
    $env:APEX_SIGNAL_SOURCE = "ea_decision_log"
    $env:APEX_DECISION_LOG_PATH = $DecisionLogPath
    $env:APEX_OUTBOX_PATH = $OutboxPath
    $env:APEX_LOG_LEVEL = "INFO"

    if (Test-Path $DecisionLogPath) {
        Write-Host "[OK] EA decision log found: $DecisionLogPath" -ForegroundColor Green
    } else {
        Write-Warning "No decision log yet at $DecisionLogPath. Attach TRIAD_v2_LIVE_EA (not GOLD_APEX_v5_06_LIVE_EA) with InpWriteDecisionLog=true; no signals are published without it."
    }

    # 7. Backend reachability check
    Write-Host "[STEP] Checking $BackendUrl/api/v1/health/ready ..." -ForegroundColor Yellow
    try {
        $health = Invoke-RestMethod -Uri "$BackendUrl/api/v1/health/ready" -TimeoutSec 10
        Write-Host "[OK] Production backend healthy: $($health | ConvertTo-Json -Compress)" -ForegroundColor Green
    } catch {
        Write-Warning "Health check returned an error (verify PR #168 is merged & deployed): $($_.Exception.Message)"
    }

    # 8. Dry-run connectivity test (--mock-mt5 --once)
    if (-not $SkipMockTest) {
        Write-Host "[STEP] Running single-cycle mock smoke test (--mock-mt5 --once) ..." -ForegroundColor Yellow
        & $venvPy -m apex_vps.run_apex_vps --mock-mt5 --once
        if ($LASTEXITCODE -ne 0) {
            Write-Warning "Mock smoke test exited with code $LASTEXITCODE. Check API key and backend APEX_ENABLED=true."
        } else {
            Write-Host "[OK] Mock push succeeded — check $BackendUrl/apex for live heartbeat!" -ForegroundColor Green
        }
    }

    # 9. Live read-only MT5 single-cycle verification
    if (Test-Path $Mt5TerminalPath) {
        Write-Host "[STEP] Running live READ-ONLY MT5 single-cycle check against $Mt5TerminalPath ..." -ForegroundColor Yellow
        & $venvPy -m apex_vps.run_apex_vps --once
        if ($LASTEXITCODE -eq 0) {
            Write-Host "[OK] Live MT5 read-only heartbeat + radar snapshot pushed cleanly!" -ForegroundColor Green
        } else {
            Write-Warning "Live MT5 check exited with code $LASTEXITCODE. Ensure GoldApex MT5 is open and logged in."
        }
    }

    # 10. Optional Windows Task Scheduler auto-start registration
    $batPath = Join-Path $AiServiceSource "apex_vps\start_apex_vps.bat"
    if ($RegisterScheduledTask) {
        $taskName = "GOLD_APEX_VPS_Sidecar"
        Write-Host "[STEP] Registering Windows Scheduled Task '$taskName' ..." -ForegroundColor Yellow
        $action = New-ScheduledTaskAction -Execute "cmd.exe" -Argument "/c `"$batPath`"" -WorkingDirectory $AiServiceSource
        $triggerBoot = New-ScheduledTaskTrigger -AtLogOn
        $settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
            -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit ([TimeSpan]::Zero)
        Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $triggerBoot -Settings $settings -Force | Out-Null
        Write-Host "[OK] Scheduled Task '$taskName' registered! Start now with: Start-ScheduledTask -TaskName '$taskName'" -ForegroundColor Green
    } else {
        Write-Host ""
        Write-Host "READY! Start live sidecar manually via:" -ForegroundColor Cyan
        Write-Host "    $batPath" -ForegroundColor White
        Write-Host "Or re-run with -RegisterScheduledTask to auto-start on VPS logon." -ForegroundColor Gray
    }
} finally {
    Pop-Location
}
