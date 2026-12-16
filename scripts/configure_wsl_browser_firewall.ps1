param([switch]$Rollback)

$ErrorActionPreference = 'Stop'
$creatorId = '{40E0AC32-46A5-438A-A0B2-2B479E8F2E90}'
$hyperVRuleName = 'AsterBrowserProxyOnly'
$hostRuleName = 'AsterBrowserEgressGateway'
$port = 31337
$backupDirectory = Join-Path $env:ProgramData 'Aster'
$backupPath = Join-Path $backupDirectory 'wsl-browser-firewall-backup.json'
$principal = [Security.Principal.WindowsPrincipal]::new([Security.Principal.WindowsIdentity]::GetCurrent())
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
  throw 'Run this script from an elevated PowerShell session.'
}

function Get-WslAdapter {
  $items = @(Get-NetIPAddress -AddressFamily IPv4 | Where-Object {
    $_.InterfaceAlias -like 'vEthernet (*WSL*' -and $_.IPAddress -notlike '169.254.*'
  })
  if ($items.Count -ne 1) { throw 'Expected exactly one active IPv4 WSL virtual adapter.' }
  $entry = $items[0]
  $bytes = ([System.Net.IPAddress]::Parse($entry.IPAddress)).GetAddressBytes()
  $remaining = [int]$entry.PrefixLength
  for ($index = 0; $index -lt 4; $index++) {
    if ($remaining -ge 8) { $mask = 255 }
    elseif ($remaining -le 0) { $mask = 0 }
    else { $mask = (256 - (1 -shl (8 - $remaining))) }
    $bytes[$index] = [byte]($bytes[$index] -band $mask)
    $remaining -= 8
  }
  $network = ([System.Net.IPAddress]::new($bytes)).ToString() + "/$($entry.PrefixLength)"
  [pscustomobject]@{
    Alias = $entry.InterfaceAlias
    Address = $entry.IPAddress
    Network = $network
  }
}

if ($Rollback) {
  if (-not (Test-Path -LiteralPath $backupPath -PathType Leaf)) {
    throw 'No Aster firewall backup exists. No settings were changed.'
  }
  $backup = Get-Content -LiteralPath $backupPath -Raw | ConvertFrom-Json
  Get-NetFirewallRule -PolicyStore ActiveStore -Name $hostRuleName -ErrorAction SilentlyContinue |
    Remove-NetFirewallRule -ErrorAction SilentlyContinue
  Get-NetFirewallHyperVRule -VMCreatorId $creatorId | Where-Object { $_.Name -eq $hyperVRuleName } |
    Remove-NetFirewallHyperVRule -ErrorAction SilentlyContinue
  Set-NetFirewallHyperVVMSetting -Name $creatorId `
    -Enabled ([string]$backup.Enabled) `
    -DefaultInboundAction ([string]$backup.DefaultInboundAction) `
    -DefaultOutboundAction ([string]$backup.DefaultOutboundAction) `
    -LoopbackEnabled ([string]$backup.LoopbackEnabled) `
    -AllowHostPolicyMerge ([string]$backup.AllowHostPolicyMerge)
  Remove-Item -LiteralPath $backupPath -Force
  Write-Output 'Removed only the Aster egress rules and restored the saved WSL Hyper-V firewall settings.'
  exit 0
}

$settings = Get-NetFirewallHyperVVMSetting -PolicyStore ActiveStore -Name $creatorId
if ($null -eq $settings -or $settings.Enabled -ne $true) {
  throw 'Hyper-V Firewall is not enabled for WSL. No firewall policy was changed.'
}
$unrelatedOutboundAllows = @(Get-NetFirewallHyperVRule -VMCreatorId $creatorId |
  Where-Object { $_.Enabled -eq 'True' -and $_.Direction -eq 'Outbound' -and
    $_.Action -eq 'Allow' -and $_.Name -ne $hyperVRuleName })
if ($unrelatedOutboundAllows.Count -gt 0) {
  throw 'An unrelated WSL outbound allow rule exists. Review it before applying the Aster egress policy. No firewall policy was changed.'
}
$adapter = Get-WslAdapter
$oldHyperRule = @(Get-NetFirewallHyperVRule -VMCreatorId $creatorId | Where-Object { $_.Name -eq $hyperVRuleName })
$oldHostRule = @(Get-NetFirewallRule -PolicyStore ActiveStore -Name $hostRuleName -ErrorAction SilentlyContinue)
if (($oldHyperRule.Count -gt 0 -and $oldHyperRule[0].DisplayName -ne 'Aster WSL browser proxy only') -or
    ($oldHostRule.Count -gt 0 -and $oldHostRule[0].DisplayName -ne 'Aster WSL browser egress gateway')) {
  throw 'A firewall rule already uses an Aster rule name with a different display name. No changes were made.'
}

if (-not (Test-Path -LiteralPath $backupPath -PathType Leaf)) {
  New-Item -ItemType Directory -Path $backupDirectory -Force | Out-Null
  [pscustomobject]@{
    Enabled = $settings.Enabled
    DefaultInboundAction = $settings.DefaultInboundAction
    DefaultOutboundAction = $settings.DefaultOutboundAction
    LoopbackEnabled = $settings.LoopbackEnabled
    AllowHostPolicyMerge = $settings.AllowHostPolicyMerge
  } | ConvertTo-Json | Set-Content -LiteralPath $backupPath -Encoding UTF8
}

$createdHyperRule = $false
$createdHostRule = $false
try {
  if ($oldHyperRule.Count -eq 0) {
    New-NetFirewallHyperVRule -Name $hyperVRuleName `
      -DisplayName 'Aster WSL browser proxy only' `
      -VMCreatorId $creatorId -Direction Outbound -Action Allow `
      -Protocol TCP -RemoteAddresses $adapter.Address -RemotePorts "$port" | Out-Null
    $createdHyperRule = $true
  }
  if ($oldHostRule.Count -eq 0) {
    New-NetFirewallRule -Name $hostRuleName `
      -DisplayName 'Aster WSL browser egress gateway' `
      -Enabled True -Direction Inbound -Action Allow -Protocol TCP `
      -LocalAddress $adapter.Address -LocalPort $port `
      -RemoteAddress $adapter.Network -InterfaceAlias $adapter.Alias `
      -Profile Any -EdgeTraversalPolicy Block | Out-Null
    $createdHostRule = $true
  }

  Set-NetFirewallHyperVVMSetting -Name $creatorId `
    -Enabled True -DefaultInboundAction Block -DefaultOutboundAction Block `
    -LoopbackEnabled False -AllowHostPolicyMerge False

  Write-Output "Applied WSL-only outbound block and gateway exception on $($adapter.Address):$port."
  Write-Output "The host inbound rule is limited to $($adapter.Network) on interface $($adapter.Alias)."
  Write-Output 'All WSL distributions using this VM creator are affected. Outbound WSL traffic is blocked except for the single gateway rule.'
  Write-Output "Rollback command: Set-ExecutionPolicy -Scope Process Bypass -Force; & '$PSCommandPath' -Rollback"
}
catch {
  if ($createdHostRule) {
    Get-NetFirewallRule -PolicyStore ActiveStore -Name $hostRuleName -ErrorAction SilentlyContinue |
      Remove-NetFirewallRule -ErrorAction SilentlyContinue
  }
  if ($createdHyperRule) {
    Get-NetFirewallHyperVRule -VMCreatorId $creatorId | Where-Object { $_.Name -eq $hyperVRuleName } |
      Remove-NetFirewallHyperVRule -ErrorAction SilentlyContinue
  }
  $backup = Get-Content -LiteralPath $backupPath -Raw | ConvertFrom-Json
  Set-NetFirewallHyperVVMSetting -Name $creatorId `
    -Enabled ([string]$backup.Enabled) `
    -DefaultInboundAction ([string]$backup.DefaultInboundAction) `
    -DefaultOutboundAction ([string]$backup.DefaultOutboundAction) `
    -LoopbackEnabled ([string]$backup.LoopbackEnabled) `
    -AllowHostPolicyMerge ([string]$backup.AllowHostPolicyMerge)
  throw
}
