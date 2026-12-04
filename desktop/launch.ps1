# IPMS-SEP desktop launcher (test version).
#
# Starts the local server and opens IPMS-SEP in its own app window (Microsoft Edge
# app mode). Needs no admin rights and changes no system settings: everything is
# kept in the repository folder and in %LOCALAPPDATA%\IPMS-SEP.
#
# Started by double-clicking IPMS-SEP.cmd in the repository folder.
# Written for Windows PowerShell 5.1 and works in Constrained Language mode.

param(
    [switch]$NoWindow,         # set up and start the server, then stop (used for checks)
    [switch]$SetSharedFolder,  # only ask for the shared Excel folder again, then stop
    [switch]$NoUpdate          # don't check GitHub for a new version this time
)

$ErrorActionPreference = 'Stop'

$Root     = Split-Path -Parent $PSScriptRoot
$Backend  = Join-Path $Root 'backend'
$Venv     = Join-Path $Backend '.venv'
$VenvPy   = Join-Path $Venv 'Scripts\python.exe'
# Bundled Python with all components (runtime\python): no install and no internet needed.
# Without it the launcher falls back to an installed Python and a .venv.
$Runtime  = Join-Path $Root 'runtime\python'
$RuntimePy = Join-Path $Runtime 'python.exe'
$Bundled  = Test-Path $RuntimePy
$Py       = if ($Bundled) { $RuntimePy } else { $VenvPy }
# Excel files put here are imported at start, new ones only (backend/app/ipdbms/autoload.py).
$DataDir  = Join-Path $Root 'data'
# Updates: the newest version on GitHub is installed at start (see Update-Tool).
$Repo     = 'NewbCooder/ipms-sep'
$Branch   = 'master'
$VersionStamp = Join-Path $Root '.installed-version'   # for copies without Git (ZIP download)
$NoUpdateFile = Join-Path $Root 'desktop\no-auto-update'  # create this file to switch updates off
$UiIndex  = Join-Path $Root 'desktop\ui\index.html'
$Icon     = Join-Path $Root 'desktop\ipms-sep.ico'
$Database = Join-Path $Backend 'ipms_sep.db'
$AppData  = Join-Path $env:LOCALAPPDATA 'IPMS-SEP'
$Logs     = Join-Path $AppData 'logs'
# This user's shared Excel folder (e.g. a Teams folder synced with OneDrive), or 'none'.
$SharedSetting = Join-Path $AppData 'shared-folder.txt'
$WindowProfile  = Join-Path $AppData 'window'
$Port     = 8000
$Url      = "http://127.0.0.1:$Port"

$Host.UI.RawUI.WindowTitle = 'IPMS-SEP launcher - keep this window open while using the app'

function Say([string]$Message) { Write-Host "  $Message" }

function Stop-WithProblem([string]$Message) {
    Write-Host ''
    Write-Host "  Problem: $Message" -ForegroundColor Red
    Write-Host ''
    Write-Host "  Logs: $Logs"
    Read-Host '  Press Enter to close'
    exit 1
}

function Invoke-Logged([string]$Exe, [string[]]$Arguments, [string]$Log, [switch]$Append) {
    # Runs a program, writes all its output to a log file, returns its exit code.
    # (Windows PowerShell 5.1 would otherwise treat normal progress text on stderr as a failure.)
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        & $Exe @Arguments 2>&1 | ForEach-Object { "$_" } | Out-File -FilePath $Log -Encoding utf8 -Append:$Append
        return $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $previous
    }
}

function Test-Server {
    try {
        $r = Invoke-WebRequest -Uri "$Url/api/health" -UseBasicParsing -TimeoutSec 2
        return ($r.StatusCode -eq 200 -and $r.Content -match '"ok"')
    } catch {
        return $false
    }
}

function Test-OwnExe([string]$Exe, [string[]]$Dirs) {
    if (-not $Exe) { return $false }
    foreach ($d in $Dirs) { if ($Exe.ToLowerInvariant().StartsWith($d.ToLowerInvariant())) { return $true } }
    return $false
}

function Get-StaleServer([switch]$Any) {
    # Process ids of the running server if it is this copy's own (bundled Python or .venv)
    # and older than the code on disk (with -Any: whatever its age); otherwise nothing.
    try {
        $health = Invoke-RestMethod -Uri "$Url/api/health" -TimeoutSec 2
        $procId = if ($health.pid) { [int]$health.pid } else {
            # Servers from before this check don't report their process id: find it by port.
            (Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction Stop | Select-Object -First 1).OwningProcess
        }
        $proc = Get-CimInstance Win32_Process -Filter "ProcessId = $procId" -ErrorAction Stop
        # The venv's python.exe starts the real interpreter as a child: check both.
        $parent = Get-CimInstance Win32_Process -Filter "ProcessId = $($proc.ParentProcessId)" -ErrorAction SilentlyContinue
        $dirs = @($Venv, $Runtime) | Where-Object { Test-Path $_ } | ForEach-Object { (Resolve-Path $_).Path + '\' }
        $ids = @()
        if (Test-OwnExe $proc.ExecutablePath $dirs) { $ids += $proc.ProcessId }
        elseif ($parent -and (Test-OwnExe $parent.ExecutablePath $dirs)) { $ids += $proc.ProcessId, $parent.ProcessId }
        if (-not $ids) { return $null }
        if ($Any) { return $ids }
        $started = (Get-Process -Id $procId -ErrorAction Stop).StartTime
        $newest = Get-ChildItem -Path (Join-Path $Backend 'app'), (Join-Path $Backend 'alembic') -Recurse -File -Filter '*.py' |
            Sort-Object LastWriteTime -Descending | Select-Object -First 1
        if ($newest -and $newest.LastWriteTime -gt $started) { return $ids }
    } catch { }
    return $null
}

function Update-Tool {
    # Installs the newest version from GitHub (public repository, no sign-in needed).
    # Never touches this copy's database, documents or data folder. Without a connection
    # this version simply starts.
    if ($NoUpdate -or (Test-Path $NoUpdateFile)) { return }
    try {
        $latest = (Invoke-RestMethod -Uri "https://api.github.com/repos/$Repo/commits/$Branch" -TimeoutSec 8 `
            -Headers @{ 'User-Agent' = 'IPMS-SEP-launcher'; 'Accept' = 'application/vnd.github+json' }).sha
    } catch {
        Say 'Could not check for updates (no connection to GitHub). Starting this version.'
        return
    }
    if (-not $latest) { return }

    $git = Get-Command git -ErrorAction SilentlyContinue
    $useGit = $git -and (Test-Path (Join-Path $Root '.git'))
    if ($useGit) {
        $previous = $ErrorActionPreference
        $ErrorActionPreference = 'Continue'
        try {
            $head = (& git -C $Root rev-parse HEAD 2>$null)
            if ($head -eq $latest) { return }
            & git -C $Root merge-base --is-ancestor $latest HEAD 2>$null
            if ($LASTEXITCODE -eq 0) { return }   # already has it (e.g. the developer's own copy)
            $onBranch = (& git -C $Root rev-parse --abbrev-ref HEAD 2>$null)
        } finally { $ErrorActionPreference = $previous }
        if ($onBranch -ne $Branch) {
            Say "A new version is available, but this copy is on branch '$onBranch': not updated."
            return
        }
    } else {
        $current = ''
        if (Test-Path $VersionStamp) { $current = (Get-Content -Path $VersionStamp -Raw).Trim() }
        if ($current -eq $latest) { return }
    }

    Say 'A new version is available: updating...'
    $own = Get-StaleServer -Any
    if ($own) {
        Stop-Process -Id $own -Force -ErrorAction SilentlyContinue
        for ($i = 0; $i -lt 20 -and (Test-Server); $i++) { Start-Sleep -Milliseconds 250 }
    }
    $updateLog = Join-Path $Logs 'update.log'

    if ($useGit) {
        $code = Invoke-Logged 'git' @('-C', $Root, 'pull', '--ff-only') $updateLog
        if ($code -ne 0) {
            Write-Host '  The update failed (files changed on this PC?). Details: update.log. Starting this version.' -ForegroundColor Yellow
        } else {
            Say 'Updated.'
        }
        return
    }

    # Copy without Git (ZIP download): fetch the new version and copy it over this one.
    $work = Join-Path $env:TEMP 'ipms-sep-update'
    try {
        if (Test-Path $work) { Remove-Item -Recurse -Force $work }
        New-Item -ItemType Directory -Force -Path $work | Out-Null
        $zip = Join-Path $work 'update.zip'
        Invoke-WebRequest -Uri "https://github.com/$Repo/archive/$latest.zip" -OutFile $zip -UseBasicParsing -TimeoutSec 300
        Expand-Archive -Path $zip -DestinationPath (Join-Path $work 'new') -Force
        $src = (Get-ChildItem -Path (Join-Path $work 'new') -Directory | Select-Object -First 1).FullName
        # Everything, without deleting anything extra (the database, documents and data stay).
        # IPMS-SEP.cmd is left alone: it is running right now.
        $code = Invoke-Logged 'robocopy.exe' @($src, $Root, '/E', '/XF', 'IPMS-SEP.cmd', '/R:2', '/W:2', '/NP', '/NJH') $updateLog
        if ($code -ge 8) { throw 'copy failed' }
        # Program folders are mirrored, so files removed in the new version disappear too.
        foreach ($dir in @('backend\app', 'backend\alembic', 'desktop\ui', 'runtime')) {
            $code = Invoke-Logged 'robocopy.exe' @((Join-Path $src $dir), (Join-Path $Root $dir), '/MIR', '/R:2', '/W:2', '/NP', '/NJH') $updateLog -Append
            if ($code -ge 8) { throw "copy of $dir failed" }
        }
        Set-Content -Path $VersionStamp -Value $latest
        Say 'Updated.'
    } catch {
        Write-Host "  The update failed ($_). Details: update.log. Starting this version." -ForegroundColor Yellow
    } finally {
        Remove-Item -Recurse -Force $work -ErrorAction SilentlyContinue
    }
}

function Get-SharedFolder([switch]$Ask) {
    # The shared folder with the Excel files, asked once per user and remembered.
    $saved = $null
    if (Test-Path $SharedSetting) { $saved = (Get-Content -Path $SharedSetting -Raw).Trim() }
    if ($saved -and -not $Ask) {
        if ($saved -eq 'none') { return $null }
        if (-not (Test-Path $saved)) {
            Write-Host "  The shared Excel folder is not reachable right now: $saved" -ForegroundColor Yellow
            Write-Host '  (Is OneDrive running and signed in?) Starting without it.' -ForegroundColor Yellow
            return $null
        }
        return $saved
    }
    if ($NoWindow) { return $null }
    Write-Host ''
    Write-Host '  Shared folder for the Excel files' -ForegroundColor White
    Write-Host '  If your team keeps the IP DBMS export in a Teams/SharePoint folder synced with OneDrive,'
    Write-Host '  open that folder in Explorer, click the address bar, copy the path and paste it here.'
    Write-Host '  New Excel files there are then imported each time IPMS-SEP starts.'
    for ($try = 0; $try -lt 3; $try++) {
        $answer = (Read-Host '  Path (or just Enter to skip)').Trim().Trim('"')
        if (-not $answer) {
            Set-Content -Path $SharedSetting -Value 'none'
            Say 'Skipped. To set it later, double-click "Set shared Excel folder.cmd" in the tool folder.'
            return $null
        }
        if (Test-Path -Path $answer -PathType Container) {
            $full = (Resolve-Path $answer).Path
            Set-Content -Path $SharedSetting -Value $full
            Say "Saved: $full"
            return $full
        }
        Write-Host '  That folder was not found. Please check the path and try again.' -ForegroundColor Yellow
    }
    Say 'No folder saved. You will be asked again at the next start.'
    return $null
}

function Find-Python {
    # Python 3.12 or newer. Tries the py launcher first, then python on PATH.
    $candidates = @(
        @{ Exe = 'py';     Args = @('-3') },
        @{ Exe = 'python'; Args = @() }
    )
    foreach ($c in $candidates) {
        $previous = $ErrorActionPreference
        $ErrorActionPreference = 'Continue'
        try {
            $out = & $c.Exe @($c.Args) -c 'import sys;print(sys.version_info[0]*100+sys.version_info[1])' 2>$null
            if ($LASTEXITCODE -eq 0 -and [int]"$out".Trim() -ge 312) { return $c }
        } catch {
        } finally {
            $ErrorActionPreference = $previous
        }
    }
    return $null
}

function Find-Browser {
    $paths = @(
        "${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe",
        "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe",
        "$env:LOCALAPPDATA\Microsoft\Edge\Application\msedge.exe",
        "$env:ProgramFiles\Google\Chrome\Application\chrome.exe",
        "${env:ProgramFiles(x86)}\Google\Chrome\Application\chrome.exe",
        "$env:LOCALAPPDATA\Google\Chrome\Application\chrome.exe"
    )
    foreach ($p in $paths) { if ($p -and (Test-Path $p)) { return $p } }
    return $null
}

function Test-AppWindowOpen {
    # Is any browser process still using this app's own window profile?
    try {
        $procs = Get-CimInstance -ClassName Win32_Process -Filter "Name = 'msedge.exe' OR Name = 'chrome.exe'"
        foreach ($p in $procs) {
            if ($p.CommandLine -and $p.CommandLine.Contains($WindowProfile)) { return $true }
        }
    } catch { }
    return $false
}

function Set-Shortcuts {
    # Desktop and Start-menu shortcuts in the user's own folders (no admin needed).
    try {
        $shell = New-Object -ComObject WScript.Shell
        $folders = @(
            [Environment]::GetFolderPath('Desktop'),
            [Environment]::GetFolderPath('Programs')
        )
        foreach ($folder in $folders) {
            if (-not $folder) { continue }
            $link = $shell.CreateShortcut((Join-Path $folder 'IPMS-SEP.lnk'))
            $target = Join-Path $Root 'IPMS-SEP.cmd'
            if ($link.TargetPath -ne $target) {
                $link.TargetPath = $target
                $link.WorkingDirectory = $Root
                $link.IconLocation = "$Icon,0"
                $link.WindowStyle = 7  # start the launcher window minimised
                $link.Description = 'IPMS-SEP (test version)'
                $link.Save()
                Say "Shortcut added: $folder"
            }
        }
    } catch {
        Say 'Could not create shortcuts on this PC (blocked by policy). Start IPMS-SEP.cmd directly instead.'
    }
}

Write-Host ''
Write-Host '  IPMS-SEP (test version)' -ForegroundColor White
Write-Host '  Test version. Your data stays in this copy on this PC.' -ForegroundColor Yellow
Write-Host ''

New-Item -ItemType Directory -Force -Path $Logs | Out-Null

if (-not (Test-Path $UiIndex)) {
    Stop-WithProblem 'The app screens are missing (desktop\ui). Get the latest version of the repository.'
}

# --- Shared folder and updates ---------------------------------------------------

if ($SetSharedFolder) {
    Get-SharedFolder -Ask | Out-Null
    Say 'If IPMS-SEP is open, close it and start it again to use this folder.'
    Read-Host '  Press Enter to close'
    exit 0
}
$Shared = Get-SharedFolder
Update-Tool

# --- Server -------------------------------------------------------------------

$server = $null
if (Test-Server) {
    # A server left running from before an update (git pull, new ZIP) would serve the new
    # screens with the old code. If it is this copy's own server and the code is newer, restart it.
    $old = Get-StaleServer
    if ($old) {
        Say 'A new version was installed: restarting the IPMS-SEP server...'
        Stop-Process -Id $old -Force -ErrorAction SilentlyContinue
        for ($i = 0; $i -lt 20 -and (Test-Server); $i++) { Start-Sleep -Milliseconds 250 }
    } else {
        Say 'IPMS-SEP server is already running.'
    }
}
if (-not (Test-Server)) {
    # 1. Python environment: bundled, or (fallback) a .venv from an installed Python
    if (-not $Bundled -and -not (Test-Path $VenvPy)) {
        $python = Find-Python
        if (-not $python) {
            Stop-WithProblem ('Python 3.12 or newer was not found. Install it from python.org ' +
                '("Install Now"; admin rights are not needed) and tick "Add python.exe to PATH".')
        }
        Say 'First start: setting up. This takes a few minutes and needs internet access...'
        $code = Invoke-Logged $python.Exe (@($python.Args) + @('-m', 'venv', $Venv)) (Join-Path $Logs 'install.log')
        if ($code -ne 0) { Stop-WithProblem 'Could not create the Python environment. Details: install.log' }
    }

    $requirements = Join-Path $Backend 'requirements.txt'
    $stamp = Join-Path $Venv '.requirements-hash'
    $hash = (Get-FileHash -Path $requirements -Algorithm SHA256).Hash
    $installed = ''
    if (Test-Path $stamp) { $installed = (Get-Content -Path $stamp -Raw).Trim() }
    if (-not $Bundled -and $installed -ne $hash) {
        Say 'Installing components...'
        $code = Invoke-Logged $VenvPy @('-m', 'pip', 'install', '--disable-pip-version-check', '--quiet', '-r', $requirements) `
            (Join-Path $Logs 'install.log') -Append
        if ($code -ne 0) {
            Stop-WithProblem ('Installing components failed. Check the internet connection (or company proxy). ' +
                'Details: install.log')
        }
        Set-Content -Path $stamp -Value $hash
    }

    # 2. Database (created empty on first run; updated after a new version), then the Excel
    #    files in the data folder: new ones only (the Import page in the app does the same).
    Push-Location $Backend
    try {
        $dbLog = Join-Path $Logs 'database.log'
        $code = Invoke-Logged $Py @('-m', 'alembic', 'upgrade', 'head') $dbLog
        if ($code -ne 0) { Stop-WithProblem 'Updating the database failed. Details: database.log' }

        $folders = @($DataDir) + @($Shared | Where-Object { $_ })
        if ($folders | Where-Object { Get-ChildItem -Path $_ -Filter '*.xlsx' -ErrorAction SilentlyContinue }) {
            Say 'Checking for new Excel files...'
            $importLog = Join-Path $Logs 'import.log'
            $env:PYTHONIOENCODING = 'utf-8'
            $code = Invoke-Logged $Py (@('-m', 'app.ipdbms.autoload') + $folders) $importLog
            Get-Content -Path $importLog -Encoding UTF8 | ForEach-Object { Say "  $_" }
            if ($code -ne 0) {
                Write-Host '  Some files could not be imported (see above). Starting anyway.' -ForegroundColor Yellow
            }
        }
    } finally {
        Pop-Location
    }

    # 3. Start the server, reachable from this PC only
    # Changes and documents are shared with the other PCs through the shared folder (app/sync).
    if ($Shared) {
        $env:IPMS_SHARED_FOLDER = $Shared
    } else {
        Remove-Item Env:IPMS_SHARED_FOLDER -ErrorAction SilentlyContinue
    }
    Say 'Starting IPMS-SEP...'
    $server = Start-Process -FilePath $Py `
        -ArgumentList @('-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', "$Port") `
        -WorkingDirectory $Backend -WindowStyle Hidden -PassThru `
        -RedirectStandardOutput (Join-Path $Logs 'server.log') `
        -RedirectStandardError (Join-Path $Logs 'server-errors.log')

    $ready = $false
    for ($i = 0; $i -lt 60; $i++) {
        if (Test-Server) { $ready = $true; break }
        if ($server.HasExited) { break }
        Start-Sleep -Milliseconds 500
    }
    if (-not $ready) {
        if (-not $server.HasExited) { Stop-Process -Id $server.Id -Force }
        Stop-WithProblem ("The server did not start. If another program uses port $Port, close it and try again. " +
            'Details: server-errors.log')
    }
}

# --- App window -----------------------------------------------------------------

if ($NoWindow) {
    Say "Check passed: the server answers at $Url"
    if ($server -and -not $server.HasExited) { Stop-Process -Id $server.Id -Force }
    exit 0
}

Set-Shortcuts

$browser = Find-Browser
if (-not $browser) {
    Say "No Edge or Chrome found. Open $Url in any browser."
} else {
    Say 'Opening the app window. Close it when you are done.'
    Start-Process -FilePath $browser -ArgumentList @(
        "--app=$Url/",
        "--user-data-dir=`"$WindowProfile`"",
        '--no-first-run',
        '--no-default-browser-check',
        '--window-size=1400,900'
    ) | Out-Null

    # Wait until the app window is closed (every browser process of its profile gone).
    Start-Sleep -Seconds 3
    while (Test-AppWindowOpen) { Start-Sleep -Seconds 2 }
}

if ($server -and -not $server.HasExited) {
    Say 'App closed. Stopping the server.'
    Stop-Process -Id $server.Id -Force
}
