# Runs inside the Windows Sandbox that test-clean-install.ps1 opens; do not run it on a real PC. It needs nothing but
# Windows itself: no Python, no .NET, no network. Every check is recorded; RESULT.json is written last, in one step.
$ErrorActionPreference = "Stop"
$in = "C:\rtsai\in"; $out = "C:\rtsai\out"; $content = "C:\rtsai\content"
if ($env:USERNAME -ne "WDAGUtilityAccount") { throw "This check only runs inside Windows Sandbox." }

$checks = New-Object System.Collections.ArrayList
function Add-Check([string]$Name, [scriptblock]$Body) {
    try { $detail = "$(& $Body)"; $passed = $true } catch { $detail = "$($_.Exception.Message)"; $passed = $false }
    [void]$checks.Add([ordered]@{ name = $Name; passed = $passed; detail = $detail })
    Add-Content -LiteralPath (Join-Path $out "progress.log") -Value "$(Get-Date -Format s) $Name passed=$passed $detail"
}
function Save-Screen([string]$Name) {
    Add-Type -AssemblyName System.Windows.Forms, System.Drawing
    $bounds = [Windows.Forms.Screen]::PrimaryScreen.Bounds
    $bitmap = New-Object Drawing.Bitmap $bounds.Width, $bounds.Height
    $graphics = [Drawing.Graphics]::FromImage($bitmap)
    $graphics.CopyFromScreen($bounds.Location, [Drawing.Point]::Empty, $bounds.Size)
    $bitmap.Save((Join-Path $out "$Name.png"), [Drawing.Imaging.ImageFormat]::Png)
    $graphics.Dispose(); $bitmap.Dispose()
}
function Stop-Game($Process) {
    if (-not $Process.HasExited) { & taskkill.exe /PID $Process.Id /T /F *> $null; $Process.WaitForExit(10000) | Out-Null }
}
function Assert-NoException([string]$Support) {
    $bad = Get-ChildItem -Path (Join-Path $Support "Logs\exception*.log") -ErrorAction SilentlyContinue | Where-Object { $_.Length -gt 0 }
    if ($bad) { throw "The game logged an exception: $((Get-Content -LiteralPath $bad[0].FullName -TotalCount 3) -join ' ')" }
}

$job = Get-Content -LiteralPath (Join-Path $in "job.json") -Raw | ConvertFrom-Json
$setup = Join-Path $in $job.installer
$install = Join-Path $env:LOCALAPPDATA "Programs\RTS AI"
$game = Join-Path $install "RTSAI.exe"

Add-Check "clean machine" {
    if (Get-Command dotnet -ErrorAction SilentlyContinue) { throw ".NET is installed here, so this is not a clean Windows." }
    if (Test-Path -LiteralPath $install) { throw "RTS AI is already installed." }
    "no .NET, no earlier RTS AI"
}
Add-Check "installer checksum" {
    if ((Get-FileHash -LiteralPath $setup -Algorithm SHA256).Hash -ne $job.sha256) { throw "Checksum mismatch." }
    $job.sha256
}
Add-Check "installer signature" {
    $signature = Get-AuthenticodeSignature -LiteralPath $setup
    if ($signature.Status -eq "Valid") { return $signature.SignerCertificate.Subject }
    if ($job.requireSignature) { throw "Not validly signed: $($signature.Status)" }
    "unsigned: SmartScreen will warn"
}
Add-Check "silent install" {
    $process = Start-Process -FilePath $setup -ArgumentList "/AI=none /S" -PassThru
    if (-not $process.WaitForExit(300000)) { throw "The installer did not finish in 5 minutes." }
    if ($process.ExitCode -ne 0) { throw "The installer exited with $($process.ExitCode)." }
    if (-not (Test-Path -LiteralPath $game)) { throw "RTSAI.exe is missing." }
    $record = Get-Content -LiteralPath (Join-Path $install "rtsai-install.json") -Raw | ConvertFrom-Json
    if ($record.version -ne $job.version) { throw "Installed version $($record.version), expected $($job.version)." }
    "$('{0:N0}' -f ((Get-ChildItem -LiteralPath $install -Recurse -File | Measure-Object Length -Sum).Sum / 1MB)) MB in the default folder, no administrator rights"
}
Add-Check "shortcuts" {
    foreach ($link in @((Join-Path ([Environment]::GetFolderPath("Programs")) "RTS AI\RTS AI.lnk"), (Join-Path ([Environment]::GetFolderPath("Desktop")) "RTS AI (Windows).lnk"))) {
        if (-not (Test-Path -LiteralPath $link)) { throw "Missing $link" }
        if ((New-Object -ComObject WScript.Shell).CreateShortcut($link).TargetPath -ne $game) { throw "$link opens something else." }
    }
    "Start menu and desktop"
}
# The first launch a player sees, in a real window.
Add-Check "first launch" {
    $support = "C:\rtsai\support-library"
    $process = Start-Process -FilePath $game -ArgumentList "Engine.SupportDir=$support" -PassThru
    try {
        for ($i = 0; $i -lt 40 -and -not $process.HasExited; $i++) { Start-Sleep -Seconds 1 }
        Save-Screen "first-launch"
        if ($process.HasExited) { throw "The game closed by itself (exit $($process.ExitCode))." }
        Assert-NoException $support
    } finally { Stop-Game $process; Copy-Item -Path (Join-Path $support "Logs") -Destination (Join-Path $out "logs-library") -Recurse -ErrorAction SilentlyContinue }
    "stayed open 40 s; look at first-launch.png"
}
# The maps and factions of test-installed-release.ps1, without a window, so a sandbox without a GPU still decides.
$games = @(
    @{ Mod = "rtsai-ra2"; Map = "ra2-defcon-6"; Bots = "Multi0:normal:america,Multi1:normal:russia" },
    @{ Mod = "rtsai"; Map = "ra2-defcon-6"; Bots = "Multi0:normal:china,Multi1:normal:iran" })
if ($job.classic) { $games += @{ Mod = "rtsai-classic-core"; Map = "a-nuclear-winter"; Bots = "Multi0:normal:england,Multi1:normal:russia" } }
foreach ($entry in $games) {
    Add-Check "skirmish $($entry.Mod)" {
        $support = "C:\rtsai\support-$($entry.Mod)"
        New-Item -ItemType Directory -Force -Path $support | Out-Null
        if ($entry.Mod -eq "rtsai-classic-core") { Copy-Item -LiteralPath $content -Destination (Join-Path $support "Content") -Recurse }
        # With Engine.LaunchPath RTSAI.exe runs the game itself instead of starting a second process.
        $arguments = "`"Engine.LaunchPath=$game`" `"Engine.EngineDir=$install`" Game.IntroductionPromptVersion=99 Debug.SystemInformationVersionPrompt=99 Game.Mod=$($entry.Mod) Engine.SupportDir=$support Game.Platform=Null Game.FetchNews=false Sound.Mute=true Launch.Map=$($entry.Map) Launch.Bots=$($entry.Bots)"
        $process = Start-Process -FilePath $game -ArgumentList $arguments -WorkingDirectory $install -PassThru
        try {
            $replay = $null
            for ($i = 0; $i -lt 240 -and -not $replay -and -not $process.HasExited; $i++) {
                Start-Sleep -Seconds 1
                $replay = Get-ChildItem -Path (Join-Path $support "Replays") -Recurse -Filter *.orarep -ErrorAction SilentlyContinue | Select-Object -First 1
            }
            if (-not $replay) { throw "The match did not start." }
            for ($i = 0; $i -lt $job.seconds -and -not $process.HasExited; $i++) { Start-Sleep -Seconds 1 }
            if ($process.HasExited) { throw "The game closed during the match (exit $($process.ExitCode))." }
            Assert-NoException $support
        } finally { Stop-Game $process; Copy-Item -Path (Join-Path $support "Logs") -Destination (Join-Path $out "logs-$($entry.Mod)") -Recurse -ErrorAction SilentlyContinue }
        "$($job.seconds) s of bots, $($entry.Bots)"
    }
}
Add-Check "uninstall" {
    $process = Start-Process -FilePath (Join-Path $install "Uninstall RTS AI.exe") -ArgumentList "/S" -PassThru
    $process.WaitForExit(120000) | Out-Null
    for ($i = 0; $i -lt 60 -and (Test-Path -LiteralPath $game); $i++) { Start-Sleep -Seconds 1 }
    if (Test-Path -LiteralPath $game) { throw "The game is still there." }
    if (Test-Path -LiteralPath "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\RTSAI") { throw "The uninstall entry is still there." }
    "nothing left behind"
}

$passed = -not @($checks | Where-Object { -not $_.passed })
$verdict = [ordered]@{
    passed = $passed; version = $job.version; installerSha256 = $job.sha256
    windows = "$((Get-CimInstance Win32_OperatingSystem).Caption) $([Environment]::OSVersion.Version)"
    scope = "Fresh Windows Sandbox: no .NET, no developer tools, no network"
    checks = @($checks)
}
$verdict | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath (Join-Path $out "RESULT.tmp") -Encoding UTF8
Rename-Item -LiteralPath (Join-Path $out "RESULT.tmp") -NewName "RESULT.json"
