# Copies the RefReplay per-trade results (Common\Files or a tester agent folder) into the project, newest first.
$dest = Join-Path $PSScriptRoot 'Files'
$cands = @()
$common = Join-Path $env:APPDATA 'MetaQuotes\Terminal\Common\Files\ref_replay_results.csv'
if (Test-Path $common) { $cands += Get-Item $common }
foreach ($root in @((Join-Path $env:APPDATA 'MetaQuotes\Tester'), 'D:\MetaQuotes\Tester')) {
    if (Test-Path $root) { $cands += Get-ChildItem $root -Recurse -Filter 'ref_replay_results.csv' -ErrorAction SilentlyContinue }
}
if ($cands.Count -eq 0) { Write-Host 'ref_replay_results.csv not found'; exit 1 }
$f = $cands | Sort-Object LastWriteTime -Descending | Select-Object -First 1
Copy-Item $f.FullName (Join-Path $dest 'ref_replay_results.csv') -Force
Write-Host "copied $($f.FullName) ($($f.Length) bytes, $($f.LastWriteTime))"
