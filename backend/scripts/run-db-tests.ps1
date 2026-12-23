<#
.SYNOPSIS
Runs run-db-tests.sh with Git Bash, so the database tests can be started from PowerShell.

.DESCRIPTION
Every argument is passed on to pytest. The shell script does all the work: it starts a throw-away
PostgreSQL + PostGIS container on 127.0.0.1:55432, runs tests/db and tests/integration and removes
the container. It is looked up in Git for Windows on purpose: a plain "bash" in PATH is often the
one of WSL, which would run the script in another Linux with other paths.

.EXAMPLE
powershell -NoProfile -ExecutionPolicy Bypass -File backend\scripts\run-db-tests.ps1 -x -k isolation
#>
$ErrorActionPreference = 'Stop'

$script = Join-Path $PSScriptRoot 'run-db-tests.sh'
$bash = $null
foreach ($base in @($env:ProgramFiles, ${env:ProgramFiles(x86)}, "$env:LOCALAPPDATA\Programs")) {
    if ($base) {
        $candidate = Join-Path $base 'Git\bin\bash.exe'
        if (Test-Path -LiteralPath $candidate) {
            $bash = $candidate
            break
        }
    }
}
if (-not $bash) {
    [Console]::Error.WriteLine('Git Bash was not found. Install Git for Windows, or run backend/scripts/run-db-tests.sh from a Git Bash window.')
    exit 14
}

& $bash $script @args
exit $LASTEXITCODE
