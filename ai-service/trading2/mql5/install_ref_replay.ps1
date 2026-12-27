# Copies the RefReplay EA and its trade list into the FxPro MT5 data folder (and Common\Files as a fallback).
$term = Join-Path $env:APPDATA 'MetaQuotes\Terminal\5A08E185CE336B177334803F286A1E5F\MQL5'
$common = Join-Path $env:APPDATA 'MetaQuotes\Terminal\Common\Files'
if (-not (Test-Path $term)) { throw "FxPro MT5 data folder not found: $term" }
New-Item -ItemType Directory -Force (Join-Path $term 'Files') | Out-Null
New-Item -ItemType Directory -Force $common | Out-Null
Copy-Item "$PSScriptRoot\Experts\RefReplay.mq5", "$PSScriptRoot\Experts\RefReplay.ex5" (Join-Path $term 'Experts') -Force
Copy-Item "$PSScriptRoot\Files\ref_trades.csv" (Join-Path $term 'Files') -Force
Copy-Item "$PSScriptRoot\Files\ref_trades.csv" $common -Force
Get-ChildItem (Join-Path $term 'Experts\RefReplay.*'), (Join-Path $term 'Files\ref_trades.csv'), (Join-Path $common 'ref_trades.csv') | Select-Object FullName, Length, LastWriteTime | Format-Table -AutoSize
