# Create the virtual environment and run the tests (Windows PowerShell).
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
python -c "import sys; sys.exit('Python 3.11 or newer is needed') if sys.version_info < (3, 11) else None"
if ($LASTEXITCODE -ne 0) { exit 1 }
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements-dev.txt
if ($LASTEXITCODE -ne 0) { exit 1 }
.\.venv\Scripts\python -m pytest
Write-Host "Done. Activate with: .\.venv\Scripts\Activate.ps1"
