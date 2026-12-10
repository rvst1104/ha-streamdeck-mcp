<#
.SYNOPSIS
    Makes the Stream Deck MCP server reachable for Home Assistant, and nobody else.

.DESCRIPTION
    Stream Deck (8.0+) only accepts MCP connections from 127.0.0.1. This script sets up a Windows
    port forwarding (netsh portproxy) from this computer's LAN address to 127.0.0.1 and a firewall
    rule that only lets your Home Assistant addresses through. Running it again is safe.

    Part of https://github.com/rvst1104/ha-streamdeck-mcp - not affiliated with Elgato or Corsair.

.PARAMETER HomeAssistant
    IPv4 addresses of Home Assistant. Shown in the integration's setup dialog. Asked for if missing.

.PARAMETER Port
    Stream Deck's MCP port. Default: read from Stream Deck's settings, else 29001.

.PARAMETER AllowLocalSubnet
    Allow the whole local subnet instead of specific addresses. Less safe: anyone on your network
    can then control Stream Deck.

.PARAMETER Status
    Show the current setup and test it. Changes nothing.

.PARAMETER Uninstall
    Remove the forwarding and the firewall rule.

.PARAMETER DryRun
    Print what would change instead of changing it.

.EXAMPLE
    .\setup-streamdeck-mcp.ps1 -HomeAssistant 192.168.1.10,192.168.1.11
#>
[Diagnostics.CodeAnalysis.SuppressMessageAttribute('PSAvoidUsingWriteHost', '', Justification = 'Interactive setup script with coloured output')]
[Diagnostics.CodeAnalysis.SuppressMessageAttribute('PSReviewUnusedParameter', '', Justification = 'Parameters are read by the functions below through script scope')]
[CmdletBinding()]
param(
    [string[]]$HomeAssistant,
    [int]$Port = 0,
    [switch]$AllowLocalSubnet,
    [switch]$Status,
    [switch]$Uninstall,
    [switch]$DryRun
)

Set-StrictMode -Version 3.0
$ErrorActionPreference = 'Stop'

$RuleName = 'Stream Deck MCP (Home Assistant)'
$RegistryKey = 'HKCU:\Software\Elgato Systems GmbH\StreamDeck'
$IssuesUrl = 'https://github.com/rvst1104/ha-streamdeck-mcp/issues'
$SkippedAdapters = 'Tailscale|ZeroTier|WireGuard|VPN|vEthernet|VirtualBox|VMware|Hyper-V|Loopback|Bluetooth'

function Write-Step([string]$Text) { Write-Host "-> $Text" -ForegroundColor Cyan }
function Write-Ok([string]$Text) { Write-Host "   OK  $Text" -ForegroundColor Green }
function Write-Note([string]$Text) { Write-Host "   $Text" -ForegroundColor Yellow }
function Write-Problem([string]$Text) { Write-Host "   !!  $Text" -ForegroundColor Red }

function Invoke-Change([string]$Description, [scriptblock]$Action) {
    if ($DryRun) {
        Write-Host "   [dry run] $Description" -ForegroundColor DarkGray
    }
    else {
        & $Action | Out-Null
        Write-Ok $Description
    }
}

function Test-Admin {
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    return ([Security.Principal.WindowsPrincipal]$identity).IsInRole(
        [Security.Principal.WindowsBuiltInRole]::Administrator)
}

function Get-HttpStatus([string]$Address, [int]$TargetPort) {
    # Any HTTP status means an HTTP server answers; $null means nothing answered.
    Add-Type -AssemblyName System.Net.Http
    $client = New-Object System.Net.Http.HttpClient
    $client.Timeout = [TimeSpan]::FromSeconds(3)
    try {
        $response = $client.GetAsync("http://${Address}:$TargetPort/mcp").GetAwaiter().GetResult()
        return [int]$response.StatusCode
    }
    catch {
        return $null
    }
    finally {
        $client.Dispose()
    }
}

function Get-StreamDeckSetting {
    $settings = [ordered]@{ Installed = $false; HttpEnabled = $false; Port = 29001; Version = $null }
    $values = Get-ItemProperty -Path $RegistryKey -ErrorAction SilentlyContinue
    if ($values) {
        $settings.Installed = $true
        $names = $values.PSObject.Properties.Name
        if ($names -contains 'MCP_http_enabled') { $settings.HttpEnabled = "$($values.MCP_http_enabled)" -eq 'true' }
        if ($names -contains 'MCP_http_port' -and "$($values.MCP_http_port)" -match '^\d+$') {
            $settings.Port = [int]$values.MCP_http_port
        }
    }
    $exe = Join-Path $env:ProgramFiles 'Elgato\StreamDeck\StreamDeck.exe'
    if (Test-Path $exe) {
        $settings.Installed = $true
        $settings.Version = (Get-Item $exe).VersionInfo.ProductVersion
    }
    return [pscustomobject]$settings
}

function Get-LanAddress {
    # IPv4 addresses of adapters that carry the default route, without VPN and virtual adapters.
    $routes = Get-NetRoute -AddressFamily IPv4 -DestinationPrefix '0.0.0.0/0' -ErrorAction SilentlyContinue
    $addresses = foreach ($route in $routes) {
        Get-NetIPAddress -AddressFamily IPv4 -InterfaceIndex $route.InterfaceIndex -ErrorAction SilentlyContinue |
            Where-Object {
                $_.InterfaceAlias -notmatch $SkippedAdapters -and
                $_.IPAddress -notlike '169.254.*' -and
                $_.IPAddress -ne '127.0.0.1'
            } |
            ForEach-Object { $_.IPAddress }
    }
    return @($addresses | Sort-Object -Unique)
}

function Get-Forwarding([int]$TargetPort) {
    # Port forwardings to 127.0.0.1:<port> that listen on the same port.
    $lines = netsh interface portproxy show v4tov4
    foreach ($line in $lines) {
        $columns = -split $line
        if ($columns.Count -eq 4 -and $columns[1] -eq "$TargetPort" -and
            $columns[2] -eq '127.0.0.1' -and $columns[3] -eq "$TargetPort") {
            [pscustomobject]@{ ListenAddress = $columns[0]; ListenPort = $TargetPort }
        }
    }
}

function Test-IPv4([string]$Text) {
    $parsed = $null
    return [System.Net.IPAddress]::TryParse($Text, [ref]$parsed) -and
        $parsed.AddressFamily -eq [System.Net.Sockets.AddressFamily]::InterNetwork
}

function Read-HomeAssistantAddress {
    Write-Host ''
    Write-Host '   Which addresses does Home Assistant use? The integration shows them in its setup dialog.'
    Write-Host '   Several are allowed, separated by commas (example: 192.168.1.10,192.168.1.11).'
    while ($true) {
        $answer = Read-Host '   Home Assistant addresses'
        $list = @($answer -split '[,\s]+' | Where-Object { $_ })
        if ($list.Count -gt 0 -and -not ($list | Where-Object { -not (Test-IPv4 $_) })) { return $list }
        Write-Problem 'Please enter IPv4 addresses like 192.168.1.10.'
    }
}

function Show-State([int]$TargetPort) {
    Write-Step 'Current setup'
    $forwardings = @(Get-Forwarding $TargetPort)
    if ($forwardings.Count -eq 0) { Write-Note 'No port forwarding to Stream Deck.' }
    foreach ($forwarding in $forwardings) {
        Write-Ok "Forwarding $($forwarding.ListenAddress):$TargetPort -> 127.0.0.1:$TargetPort"
    }
    $rule = Get-NetFirewallRule -DisplayName $RuleName -ErrorAction SilentlyContinue
    if ($rule) {
        $remote = ($rule | Get-NetFirewallAddressFilter).RemoteAddress -join ', '
        $state = if ("$($rule.Enabled)" -eq 'True') { 'enabled' } else { 'DISABLED' }
        Write-Ok "Firewall rule '$RuleName' ($state), allows: $remote"
    }
    else {
        Write-Note "No firewall rule '$RuleName'."
    }
    $service = Get-Service iphlpsvc -ErrorAction SilentlyContinue
    if ($service -and "$($service.Status)" -ne 'Running') {
        Write-Problem 'The service "IP Helper" (iphlpsvc) is not running; port forwarding needs it.'
    }
    return $forwardings
}

function Test-Forwarding($Forwardings, [int]$TargetPort) {
    Write-Step 'Testing'
    $working = @()
    foreach ($forwarding in $Forwardings) {
        $address = $forwarding.ListenAddress
        if ($null -ne (Get-HttpStatus $address $TargetPort)) {
            Write-Ok "Stream Deck answers on ${address}:$TargetPort"
            $working += $address
        }
        else {
            Write-Problem "No answer on ${address}:$TargetPort"
        }
    }
    Write-Note 'The firewall cannot be tested from this computer; Home Assistant will show if it blocks.'
    return $working
}

function Invoke-Elevated([int]$TargetPort, [string[]]$Allowed) {
    # Started from a script block (irm | ...), there is no file to elevate: save a copy first.
    $path = Join-Path $env:TEMP 'setup-streamdeck-mcp.ps1'
    Set-Content -Path $path -Value $script:ScriptText -Encoding UTF8
    $arguments = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-NoExit', '-File', "`"$path`"", '-Port', $TargetPort)
    if ($Uninstall) { $arguments += '-Uninstall' }
    elseif ($AllowLocalSubnet) { $arguments += '-AllowLocalSubnet' }
    else { $arguments += @('-HomeAssistant', ($Allowed -join ',')) }
    $shell = (Get-Process -Id $PID).Path
    Write-Step 'Asking for administrator rights (a new window opens)'
    Start-Process -FilePath $shell -ArgumentList $arguments -Verb RunAs
}

function Invoke-Main {
    Write-Host ''
    Write-Host 'Stream Deck MCP setup for Home Assistant' -ForegroundColor White
    Write-Host '========================================' -ForegroundColor White

    $settings = Get-StreamDeckSetting
    $targetPort = if ($Port -gt 0) { $Port } else { $settings.Port }

    if ($Status) {
        $forwardings = @(Show-State $targetPort)
        if (@($forwardings).Count -gt 0) { Test-Forwarding $forwardings $targetPort | Out-Null }
        return
    }

    if ($Uninstall) {
        if (-not $DryRun -and -not (Test-Admin)) { Invoke-Elevated $targetPort @(); return }
        Write-Step 'Removing'
        foreach ($forwarding in @(Get-Forwarding $targetPort)) {
            $address = $forwarding.ListenAddress
            Invoke-Change "Removed forwarding ${address}:$targetPort" {
                netsh interface portproxy delete v4tov4 "listenaddress=$address" "listenport=$targetPort"
            }
        }
        if (Get-NetFirewallRule -DisplayName $RuleName -ErrorAction SilentlyContinue) {
            Invoke-Change "Removed firewall rule '$RuleName'" { Remove-NetFirewallRule -DisplayName $RuleName }
        }
        Write-Host ''
        if ($DryRun) { Write-Host 'Dry run finished; nothing was changed.' -ForegroundColor Green }
        else { Write-Host 'Done. Stream Deck is only reachable from this computer again.' -ForegroundColor Green }
        return
    }

    # 1. Stream Deck itself
    Write-Step 'Checking Stream Deck'
    $problems = @()
    if (-not $settings.Installed) { $problems += 'Stream Deck does not seem to be installed.' }
    elseif ($settings.Version -and [version]($settings.Version -replace '[^\d.].*$', '') -lt [version]'8.0') {
        $problems += "Stream Deck $($settings.Version) is too old; version 8.0 or later is needed."
    }
    elseif (-not $settings.HttpEnabled) {
        $problems += 'The HTTP server of Stream Deck is off. Turn it on: Stream Deck -> Preferences -> AI -> HTTP server.'
    }
    elseif ($null -eq (Get-HttpStatus '127.0.0.1' $targetPort)) {
        $problems += "Stream Deck does not answer on 127.0.0.1:$targetPort. Is the app running, with the HTTP server on (Preferences -> AI)?"
    }
    if ($problems) {
        $problems | ForEach-Object { Write-Problem $_ }
        if (-not $DryRun) { return }
        Write-Note 'Dry run: continuing anyway.'
    }
    else {
        $version = if ($settings.Version) { " $($settings.Version)" } else { '' }
        Write-Ok "Stream Deck$version answers on 127.0.0.1:$targetPort"
    }

    # 2. Who may connect
    if ($AllowLocalSubnet) {
        $allowed = @('LocalSubnet')
        Write-Note 'Allowing your whole local subnet: anyone on your network can control Stream Deck.'
    }
    else {
        $allowed = @($HomeAssistant | ForEach-Object { $_ -split '[,\s]+' } | Where-Object { $_ })
        $invalid = @($allowed | Where-Object { -not (Test-IPv4 $_) })
        if ($invalid) { Write-Problem "Not an IPv4 address: $($invalid -join ', ')"; $allowed = @() }
        if ($allowed.Count -eq 0) {
            if ($DryRun) { $allowed = @('192.0.2.10') } else { $allowed = @(Read-HomeAssistantAddress) }
        }
    }

    $lanAddresses = @(Get-LanAddress)
    if ($lanAddresses.Count -eq 0) {
        Write-Problem 'This computer has no LAN address with a default route (is it connected to the network?).'
        if (-not $DryRun) { return }
    }

    if (-not $DryRun -and -not (Test-Admin)) { Invoke-Elevated $targetPort $allowed; return }

    # 3. Forwarding: one per LAN address. Stream Deck keeps 127.0.0.1; binding 0.0.0.0 on the same
    #    port could stop Stream Deck from starting after a reboot, so specific addresses only.
    Write-Step 'Port forwarding'
    $service = Get-Service iphlpsvc
    if ("$($service.StartType)" -ne 'Automatic' -or "$($service.Status)" -ne 'Running') {
        Invoke-Change 'Service "IP Helper" (iphlpsvc) set to start automatically and running' {
            Set-Service iphlpsvc -StartupType Automatic
            Start-Service iphlpsvc
        }
    }
    foreach ($forwarding in @(Get-Forwarding $targetPort)) {
        if ($lanAddresses -notcontains $forwarding.ListenAddress) {
            $old = $forwarding.ListenAddress
            Invoke-Change "Removed outdated forwarding ${old}:$targetPort" {
                netsh interface portproxy delete v4tov4 "listenaddress=$old" "listenport=$targetPort"
            }
        }
    }
    $existing = @(Get-Forwarding $targetPort | ForEach-Object { $_.ListenAddress })
    foreach ($address in $lanAddresses) {
        if ($existing -contains $address) { Write-Ok "Forwarding ${address}:$targetPort already set up"; continue }
        Invoke-Change "Forwarding ${address}:$targetPort -> 127.0.0.1:$targetPort" {
            netsh interface portproxy add v4tov4 "listenaddress=$address" "listenport=$targetPort" `
                connectaddress=127.0.0.1 "connectport=$targetPort"
        }
    }

    # 4. Firewall
    Write-Step 'Firewall'
    if (Get-NetFirewallRule -DisplayName $RuleName -ErrorAction SilentlyContinue) {
        Invoke-Change "Replaced the old rule '$RuleName'" { Remove-NetFirewallRule -DisplayName $RuleName }
    }
    Invoke-Change "Rule '$RuleName': TCP $targetPort only from $($allowed -join ', ')" {
        New-NetFirewallRule -DisplayName $RuleName -Direction Inbound -Protocol TCP `
            -LocalPort $targetPort -RemoteAddress $allowed -Action Allow -Profile Any `
            -Description 'Lets Home Assistant reach the Stream Deck MCP server (ha-streamdeck-mcp).'
    }

    # 5. Test and tell the user what to enter
    if ($DryRun) { Write-Host ''; Write-Host 'Dry run finished; nothing was changed.' -ForegroundColor Green; return }
    $working = @(Test-Forwarding @(Get-Forwarding $targetPort) $targetPort)
    Write-Host ''
    if ($working.Count -gt 0) {
        Write-Host 'Done. In Home Assistant enter:' -ForegroundColor Green
        Write-Host "   Host: $($working[0])" -ForegroundColor Green
        Write-Host "   Port: $targetPort" -ForegroundColor Green
        Write-Host ''
        Write-Host '   Tip: give this computer a fixed IP address in your router. If it changes, run this again.'
    }
    else {
        Write-Problem "The forwarding does not answer. Please report this at $IssuesUrl"
    }
}

$script:ScriptText = $MyInvocation.MyCommand.ScriptBlock.ToString()
Invoke-Main
