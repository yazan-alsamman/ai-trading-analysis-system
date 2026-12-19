# TRIAD: one-step setup on a Windows VPS (docs/VPS_SETUP.md does the same by hand).
#
# Before: FxPro MT5 installed in its default folder, opened once, logged in to TRIAD's demo account.
# Run in PowerShell as Administrator, in the folder that holds triad_vps.zip and this file:
#     powershell -ExecutionPolicy Bypass -File .\setup_vps.ps1
# It downloads Python 3.11.9 (python.org) and uv (astral.sh) if they are missing. It never starts
# trading: Algo Trading, the EAs on the charts and the services stay with you.

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"  # Windows PowerShell 5.1 downloads crawl with the progress bar on
$Root = "C:\TRIAD"
$TS = "$Root\trading_senior"
$AI = "$Root\ai-service"
$MT5 = "C:\Program Files\FxPro Markets MT5"
function Step($m) { Write-Host "`n== $m" -ForegroundColor Cyan }
function Ok($m) { Write-Host "   OK  $m" -ForegroundColor Green }
function Bad($m) { Write-Host "   !!  $m" -ForegroundColor Red }

Step "1. Unpack to $Root"
$zip = Join-Path $PSScriptRoot "triad_vps.zip"
if (-not (Test-Path $zip)) { throw "triad_vps.zip is not next to this script" }
if (Test-Path "$TS\src") { Ok "already unpacked (delete $Root to unpack again)" }
else { Expand-Archive $zip -DestinationPath $Root; Ok "unpacked" }
New-Item -ItemType Directory -Force "$TS\data\live" | Out-Null

Step "2. Python 3.11.9"
$py311 = $null
try { $py311 = (& py -3.11 -c "import sys; print(sys.executable)") 2>$null } catch {}
if (-not $py311) {
    $exe = Join-Path $env:TEMP "python-3.11.9-amd64.exe"
    Invoke-WebRequest "https://www.python.org/ftp/python/3.11.9/python-3.11.9-amd64.exe" -OutFile $exe
    Start-Process $exe -Wait -ArgumentList "/quiet InstallAllUsers=1 PrependPath=1 Include_launcher=1 Include_test=0"
    $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [Environment]::GetEnvironmentVariable("Path", "User")
    $py311 = (& py -3.11 -c "import sys; print(sys.executable)")
}
Ok $py311
# LightGBM's DLL needs the Visual C++ 2015-2022 runtime, which a fresh Windows Server lacks
if (-not (Test-Path "$env:WINDIR\System32\vcruntime140_1.dll") -or -not (Test-Path "$env:WINDIR\System32\vcomp140.dll")) {
    $vc = Join-Path $env:TEMP "vc_redist.x64.exe"
    Invoke-WebRequest "https://aka.ms/vs/17/release/vc_redist.x64.exe" -OutFile $vc
    Start-Process $vc -Wait -ArgumentList "/install /quiet /norestart"
}
if (Test-Path "$env:WINDIR\System32\vcomp140.dll") { Ok "Visual C++ runtime" } else { Bad "Visual C++ runtime still missing" }

Step "3. TRIAD's environment (trading_senior\.venv)"
if (-not (Test-Path "$TS\.venv\Scripts\python.exe")) { & py -3.11 -m venv "$TS\.venv" }
& "$TS\.venv\Scripts\python.exe" -m pip install --quiet --upgrade pip
& "$TS\.venv\Scripts\python.exe" -m pip install --quiet -r "$TS\vps\requirements-live.txt"
& "$TS\.venv\Scripts\python.exe" -m pip install --quiet -e $TS
Ok "packages installed"

Step "4. uv and ai-service's environment (for SWARM arm F)"
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Invoke-RestMethod https://astral.sh/uv/install.ps1 | Invoke-Expression
    $env:Path = "$env:USERPROFILE\.local\bin;" + $env:Path
}
Push-Location $AI
& uv sync --python 3.13 --extra research --frozen  # the laptop's version; without it uv takes the newest
Pop-Location
[Environment]::SetEnvironmentVariable("TSR_OLD_PROJECT", $AI, "Machine")
$env:TSR_OLD_PROJECT = $AI
Ok "TSR_OLD_PROJECT = $AI"

Step "5. EAs and the calendar script into MT5"
if (-not (Test-Path "$MT5\terminal64.exe")) { Bad "FxPro MT5 is not in ${MT5}. Install it, open it once, run this script again"; exit 1 }
$data = Get-ChildItem "$env:APPDATA\MetaQuotes\Terminal" -Directory -ErrorAction SilentlyContinue |
    Where-Object { (Test-Path "$($_.FullName)\origin.txt") -and ((Get-Content "$($_.FullName)\origin.txt" -Raw) -like "*FxPro Markets MT5*") } |
    Select-Object -First 1
if (-not $data) { Bad "no MT5 data folder yet: open MT5 once, log in, close it, run this script again"; exit 1 }
$q = "$($data.FullName)\MQL5"
Copy-Item "$TS\mql5_v2\INTRA5_Bridge_v2.ex5", "$TS\mql5_v2\INTRAF_Bridge_v2.ex5" "$q\Experts\" -Force
Copy-Item "$TS\tools\mql5\ExportCalendar.mq5" "$q\Scripts\" -Force
& "$MT5\metaeditor64.exe" /compile:"$q\Scripts\ExportCalendar.mq5" /log | Out-Null
Ok "EAs in $q\Experts; ExportCalendar in Scripts"

Step "6. Start at log on (Task Scheduler: TRIAD)"
$act = New-ScheduledTaskAction -Execute "$TS\vps\start_triad.bat" -WorkingDirectory $TS
$trg = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
$set = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -AllowStartIfOnBatteries
Register-ScheduledTask -TaskName "TRIAD" -Action $act -Trigger $trg -Settings $set -RunLevel Highest -User $env:USERNAME -Force | Out-Null
Disable-ScheduledTask -TaskName "TRIAD" | Out-Null
Ok "task TRIAD registered but DISABLED: after the dry runs, turn it on with  Enable-ScheduledTask -TaskName TRIAD"

Step "7. Checks"
& "$TS\.venv\Scripts\python.exe" -c "import tsr, lightgbm, MetaTrader5, pandas; from tsr import calendar as c; print('   calendar to', c.load_all()['ts'].max())"
if ($LASTEXITCODE -eq 0) { Ok "TRIAD imports" } else { Bad "TRIAD imports" }
$probe = Join-Path $env:TEMP "triad_probe"
New-Item -ItemType Directory -Force $probe | Out-Null
& "$TS\.venv\Scripts\python.exe" -c "from tsr.data import load_bars; b=load_bars('XAUUSD', start='2026-10-01', allow_lockbox=True); b[['open','high','low','close','tick_volume','spread']].to_parquet(r'$probe\bars.parquet'); print('   bars', len(b))"
Push-Location $AI
& "$AI\.venv\Scripts\python.exe" "$TS\scripts\oldsig_gen.py" --bars "$probe\bars.parquet" --out "$probe\mom.parquet"
$rc = $LASTEXITCODE
Pop-Location
if ($rc -eq 0) { Ok "SWARM arm F (oldsig_gen) runs" } else { Bad "oldsig_gen failed: SWARM would stop" }
if (-not (Test-Path "$TS\.env")) { Bad "no .env: copy it by hand from the laptop for Telegram (the services also run without it)" }

Write-Host "`nDone. Left for you: attach the 3 EAs (docs/VPS_SETUP.md 5.2), run ExportCalendar once, the dry runs (6), auto-logon (7.1)." -ForegroundColor Yellow
