<#
.SYNOPSIS
Install, play and uninstall an RTS AI release on a Windows that has never seen it: a fresh Windows Sandbox.

.DESCRIPTION
test-installed-release.ps1 runs on the build machine, which already has .NET, the SDKs and the graphics runtimes, so it
cannot notice a file the installer forgot. Windows Sandbox starts from a clean Windows every time and is thrown away
afterwards. This script maps the installer (read-only) and a results folder into one, runs clean-install-check.ps1 there
and waits for its verdict. Nothing is installed on this PC, and the sandbox has no network.

Requires Windows 10/11 Pro, Enterprise or Education with the feature switched on once, in an elevated PowerShell:
    Enable-WindowsOptionalFeature -Online -FeatureName Containers-DisposableClientVM -All
Only one sandbox can run at a time; the script stops if one is open.

.EXAMPLE
packaging\windows\test-clean-install.ps1 -Installer D:\out\RTSAI-0.4.0-alpha.7-win-x64-setup.exe -Version 0.4.0-alpha.7 `
    -Results F:\work\clean-install-20261223\results -RequireSignature
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$Installer,
    [Parameter(Mandatory = $true)][string]$Version,
    # A new or empty folder: RESULT.json, a screenshot and the game's logs land here.
    [Parameter(Mandatory = $true)][string]$Results,
    # A Content folder holding Classic's freeware Red Alert files (Content\ra\v2); without it Classic's skirmish is not run.
    [string]$ClassicContent,
    [switch]$RequireSignature,
    [int]$Seconds = 60,
    [int]$TimeoutMinutes = 20
)
$ErrorActionPreference = "Stop"

$sandbox = Join-Path $env:WINDIR "System32\WindowsSandbox.exe"
if (-not (Test-Path -LiteralPath $sandbox)) {
    throw "Windows Sandbox is off. In an elevated PowerShell: Enable-WindowsOptionalFeature -Online -FeatureName Containers-DisposableClientVM -All, then restart."
}
if (Get-Process -Name "WindowsSandbox*" -ErrorAction SilentlyContinue) { throw "A Windows Sandbox is already open. Close it first; only one can run." }

$Installer = (Resolve-Path -LiteralPath $Installer).Path
$Results = [IO.Path]::GetFullPath($Results)
New-Item -ItemType Directory -Force -Path $Results | Out-Null
if (Get-ChildItem -LiteralPath $Results -Force) { throw "The results folder is not empty: $Results" }

# Only the installer and the check are visible inside, not the folder they came from.
$share = Join-Path ([IO.Path]::GetTempPath()) ("rtsai-clean-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $share | Out-Null
try {
    Copy-Item -LiteralPath $Installer -Destination $share
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot "clean-install-check.ps1") -Destination $share
    [ordered]@{
        installer = [IO.Path]::GetFileName($Installer)
        sha256 = (Get-FileHash -LiteralPath $Installer -Algorithm SHA256).Hash
        version = $Version; seconds = $Seconds; requireSignature = [bool]$RequireSignature; classic = [bool]$ClassicContent
    } | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $share "job.json") -Encoding UTF8

    $folders = @(@($share, "C:\rtsai\in", "true"), @($Results, "C:\rtsai\out", "false"))
    if ($ClassicContent) {
        $ClassicContent = (Resolve-Path -LiteralPath $ClassicContent).Path
        if (-not (Test-Path -LiteralPath (Join-Path $ClassicContent "ra\v2"))) { throw "No ra\v2 in $ClassicContent" }
        $folders += , @($ClassicContent, "C:\rtsai\content", "true")
    }
    $mapped = foreach ($folder in $folders) {
        $path = [Security.SecurityElement]::Escape($folder[0])
        "<MappedFolder><HostFolder>$path</HostFolder><SandboxFolder>$($folder[1])</SandboxFolder><ReadOnly>$($folder[2])</ReadOnly></MappedFolder>"
    }
    $configuration = Join-Path $share "rtsai.wsb"
    @"
<Configuration>
  <Networking>Disable</Networking>
  <ClipboardRedirection>Disable</ClipboardRedirection>
  <AudioInput>Disable</AudioInput>
  <VGpu>Enable</VGpu>
  <MemoryInMB>8192</MemoryInMB>
  <MappedFolders>$($mapped -join '')</MappedFolders>
  <LogonCommand><Command>powershell.exe -NoProfile -ExecutionPolicy Bypass -File C:\rtsai\in\clean-install-check.ps1</Command></LogonCommand>
</Configuration>
"@ | Set-Content -LiteralPath $configuration -Encoding UTF8

    Start-Process -FilePath $sandbox -ArgumentList "`"$configuration`""
    $result = Join-Path $Results "RESULT.json"
    $deadline = (Get-Date).AddMinutes($TimeoutMinutes)
    while (-not (Test-Path -LiteralPath $result) -and (Get-Date) -lt $deadline) { Start-Sleep -Seconds 3 }
    if (-not (Test-Path -LiteralPath $result)) { throw "No verdict after $TimeoutMinutes minutes; see $Results. The sandbox is left open." }
    Start-Sleep -Seconds 1
    $verdict = Get-Content -LiteralPath $result -Raw | ConvertFrom-Json
    $verdict.checks | Format-Table name, passed, detail -AutoSize -Wrap | Out-Host
    if (-not $verdict.passed) { throw "The clean install failed; see $Results." }
    Write-Host "Clean install passed on $($verdict.windows). Close the sandbox window to discard it."
} finally {
    # The open sandbox still reads the share; leave it for Windows' temp cleanup when it cannot be removed yet.
    Remove-Item -LiteralPath $share -Recurse -Force -ErrorAction SilentlyContinue
}
