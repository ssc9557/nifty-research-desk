$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$py = $null
$cmd = Get-Command python -ErrorAction SilentlyContinue
if ($cmd) { $py = $cmd.Source }
if (-not $py) {
  $fallback = Join-Path $env:LocalAppData "Programs\Python\Python312\python.exe"
  if (Test-Path $fallback) { $py = $fallback }
}
if (-not $py) {
  throw "Python 3.12+ was not found. Install it and re-run, or put python on PATH."
}
Start-Process -FilePath $py -ArgumentList "-m","uvicorn","main:app","--host","127.0.0.1","--port","8787" -WorkingDirectory (Join-Path $root "backend")
Start-Process -FilePath "npm" -ArgumentList "run","dev" -WorkingDirectory (Join-Path $root "frontend")
Write-Output "Desk starting at http://127.0.0.1:5173"
