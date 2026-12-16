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
    NetworkFilterAddress = ConvertTo-NetworkFilterAddress $network
  }
}

function ConvertTo-NetworkFilterAddress {
  param([string]$NetworkCidr)
  $parts = $NetworkCidr.Split('/')
  if ($parts.Count -ne 2) { throw 'Invalid saved WSL network CIDR.' }
  $address = [System.Net.IPAddress]::Parse($parts[0])
  if ($address.AddressFamily -ne [System.Net.Sockets.AddressFamily]::InterNetwork) {
    throw 'The WSL firewall rule requires an IPv4 network.'
  }
  $remaining = [int]$parts[1]
  if ($remaining -lt 0 -or $remaining -gt 32) { throw 'Invalid WSL network prefix.' }
  $maskBytes = [byte[]]@(0, 0, 0, 0)
  for ($index = 0; $index -lt 4; $index++) {
    if ($remaining -ge 8) { $mask = 255 }
    elseif ($remaining -le 0) { $mask = 0 }
    else { $mask = (256 - (1 -shl (8 - $remaining))) }
    $maskBytes[$index] = [byte]$mask
    $remaining -= 8
  }
  $maskAddress = ([System.Net.IPAddress]::new($maskBytes)).ToString()
  return "$($address.ToString())/$maskAddress"
}

function ConvertTo-BackupSettingValue {
  param($Value, [type]$SettingType)
  $text = [string]$Value
  if ($SettingType -eq [bool]) {
    if ($text -in @('1', 'True')) { return 'True' }
    if ($text -in @('0', 'False')) { return 'False' }
    throw 'The firewall backup contains an unsupported boolean setting value.'
  }
  if (-not $SettingType.IsEnum) {
    throw 'The firewall setting type is unsupported.'
  }
  $number = 0
  if ([int]::TryParse($text, [ref]$number)) {
    $enumValue = [enum]::ToObject($SettingType, $number)
    if ([enum]::IsDefined($SettingType, $enumValue)) { return $enumValue.ToString() }
  }
  if ([enum]::IsDefined($SettingType, $text)) { return $text }
  throw 'The firewall backup contains an unsupported setting value.'
}

function Test-AsterHyperVRule {
  param($Rule, [string]$Address, [int]$AllowedPort)
  if ($null -eq $Rule) { return $false }
  $remotePorts = @($Rule.RemotePorts | ForEach-Object { "$($_)" })
  $remoteAddresses = @($Rule.RemoteAddresses | ForEach-Object { "$($_)" })
  return ($Rule.Name -eq $hyperVRuleName -and
    $Rule.DisplayName -eq 'Aster WSL browser proxy only' -and
    $Rule.Enabled -eq 'True' -and $Rule.Direction -eq 'Outbound' -and
    $Rule.Action -eq 'Allow' -and $Rule.Protocol -eq 'TCP' -and
    $remotePorts.Count -eq 1 -and $remotePorts[0] -eq "$AllowedPort" -and
    $remoteAddresses.Count -eq 1 -and $remoteAddresses[0] -eq $Address)
}

function Test-AsterHostRule {
  param($Rule, $Adapter, [int]$AllowedPort)
  if ($null -eq $Rule) { return $false }
  $portFilter = $Rule | Get-NetFirewallPortFilter
  $addressFilter = $Rule | Get-NetFirewallAddressFilter
  $interfaceFilter = $Rule | Get-NetFirewallInterfaceFilter
  $localAddresses = @($addressFilter.LocalAddress | ForEach-Object { "$($_)" })
  $remoteAddresses = @($addressFilter.RemoteAddress | ForEach-Object { "$($_)" })
  $localPorts = @($portFilter.LocalPort | ForEach-Object { "$($_)" })
  $remotePorts = @($portFilter.RemotePort | ForEach-Object { "$($_)" })
  $interfaces = @($interfaceFilter.InterfaceAlias | ForEach-Object { "$($_)" })
  return ($Rule.Name -eq $hostRuleName -and
    $Rule.DisplayName -eq 'Aster WSL browser egress gateway' -and
    $Rule.Enabled -eq 'True' -and $Rule.Direction -eq 'Inbound' -and
    $Rule.Action -eq 'Allow' -and $Rule.Profile -eq 'Any' -and
    $Rule.EdgeTraversalPolicy -eq 'Block' -and $portFilter.Protocol -eq 'TCP' -and
    $localPorts.Count -eq 1 -and $localPorts[0] -eq "$AllowedPort" -and
    $remotePorts.Count -eq 1 -and $remotePorts[0] -eq 'Any' -and
    $localAddresses.Count -eq 1 -and $localAddresses[0] -eq $Adapter.Address -and
    $remoteAddresses.Count -eq 1 -and $remoteAddresses[0] -eq $Adapter.NetworkFilterAddress -and
    $interfaces.Count -eq 1 -and $interfaces[0] -eq $Adapter.Alias)
}

function Test-WslCoreInboundRule {
  param($Rule)
  if ($null -eq $Rule) { return $false }
  $guid = $creatorId.Trim('{}').ToLowerInvariant()
  $signatures = @(
    [pscustomobject]@{ Id = 'ICMPv4'; Display = 'WslCore Inbound ICMPv4 Default Allow Rule'; Protocol = 'ICMPv4'; LocalPorts = @('3', '11'); LocalAddress = 'Any' },
    [pscustomobject]@{ Id = 'ICMPv6'; Display = 'WslCore Inbound ICMPv6 Default Allow Rule'; Protocol = 'ICMPv6'; LocalPorts = @('1', '3', '135', '136'); LocalAddress = 'Any' },
    [pscustomobject]@{ Id = 'mDNS-IPv4'; Display = 'WslCore Inbound IPv4 mDNS Default Allow Rule'; Protocol = 'UDP'; LocalPorts = @('5353'); LocalAddress = '224.0.0.251' },
    [pscustomobject]@{ Id = 'mDNS-IPv6'; Display = 'WslCore Inbound IPv6 mDNS Default Allow Rule'; Protocol = 'UDP'; LocalPorts = @('5353'); LocalAddress = 'ff02::fb' }
  )
  foreach ($signature in $signatures) {
    $expectedName = "WslCore-Allow-Inbound-$($signature.Id)-1-$guid"
    if ($Rule.Name -ne $expectedName) { continue }
    $localPorts = @($Rule.LocalPorts | ForEach-Object { "$($_)" } | Sort-Object)
    $expectedPorts = @($signature.LocalPorts | Sort-Object)
    $localAddresses = @($Rule.LocalAddresses | ForEach-Object { "$($_)" })
    $remotePorts = @($Rule.RemotePorts | ForEach-Object { "$($_)" })
    $remoteAddresses = @($Rule.RemoteAddresses | ForEach-Object { "$($_)" })
    return ($Rule.DisplayName -eq $signature.Display -and $Rule.Enabled -eq 'True' -and
      $Rule.Direction -eq 'Inbound' -and $Rule.Action -eq 'Allow' -and
      $Rule.Protocol -eq $signature.Protocol -and $Rule.Profiles -eq 'Any' -and
      ($localPorts -join ',') -eq ($expectedPorts -join ',') -and
      $localAddresses.Count -eq 1 -and $localAddresses[0] -eq $signature.LocalAddress -and
      $remotePorts.Count -eq 1 -and $remotePorts[0] -eq 'Any' -and
      $remoteAddresses.Count -eq 1 -and $remoteAddresses[0] -eq 'Any')
  }
  return $false
}

if ($Rollback) {
  if (-not (Test-Path -LiteralPath $backupPath -PathType Leaf)) {
    throw 'No Aster firewall backup exists. No settings were changed.'
  }
  $backup = Get-Content -LiteralPath $backupPath -Raw | ConvertFrom-Json
  $hyperRules = @(Get-NetFirewallHyperVRule -VMCreatorId $creatorId |
    Where-Object { $_.Name -eq $hyperVRuleName })
  $hostRules = @(Get-NetFirewallRule -PolicyStore ActiveStore -Name $hostRuleName -ErrorAction SilentlyContinue)
  $backupProperties = @($backup.PSObject.Properties.Name)
  $hasOwnershipMetadata = ($backup.Version -eq 2 -and $backup.VMCreatorId -eq $creatorId -and
    $backupProperties -contains 'CreatedHyperVRule' -and $backupProperties -contains 'CreatedHostRule' -and
    $backupProperties -contains 'HostAddress' -and $backupProperties -contains 'HostNetwork' -and
    $backupProperties -contains 'HostInterface' -and $backupProperties -contains 'GatewayPort')
  if (-not $hasOwnershipMetadata -and ($hyperRules.Count -gt 0 -or $hostRules.Count -gt 0)) {
    throw 'The backup cannot prove ownership of the existing Aster-named rules. No firewall settings were changed.'
  }
  if ($hasOwnershipMetadata) {
    $backupAdapter = [pscustomobject]@{
      Address = [string]$backup.HostAddress
      Network = [string]$backup.HostNetwork
      NetworkFilterAddress = ConvertTo-NetworkFilterAddress ([string]$backup.HostNetwork)
      Alias = [string]$backup.HostInterface
    }
    if (($hyperRules.Count -gt 0 -and
        ($backup.CreatedHyperVRule -ne $true -or
          @($hyperRules | Where-Object {
            -not (Test-AsterHyperVRule $_ $backupAdapter.Address ([int]$backup.GatewayPort))
          }).Count -gt 0)) -or
        ($hostRules.Count -gt 0 -and
          ($backup.CreatedHostRule -ne $true -or
            @($hostRules | Where-Object {
              -not (Test-AsterHostRule $_ $backupAdapter ([int]$backup.GatewayPort))
            }).Count -gt 0))) {
      throw 'A named firewall rule no longer matches the saved Aster policy. No firewall settings were changed.'
    }
    if ($backup.CreatedHostRule -eq $true) {
      $hostRules | Remove-NetFirewallRule -ErrorAction Stop
    }
    if ($backup.CreatedHyperVRule -eq $true) {
      $hyperRules | Remove-NetFirewallHyperVRule -ErrorAction Stop
    }
  }
  if (@(Get-NetFirewallRule -PolicyStore ActiveStore -Name $hostRuleName -ErrorAction SilentlyContinue).Count -gt 0 -or
      @(Get-NetFirewallHyperVRule -VMCreatorId $creatorId | Where-Object { $_.Name -eq $hyperVRuleName }).Count -gt 0) {
    throw 'Aster firewall rule removal could not be verified. The backup has been retained.'
  }
  $currentSettings = Get-NetFirewallHyperVVMSetting -PolicyStore ActiveStore -Name $creatorId
  $booleanType = $currentSettings.Enabled.GetType()
  $actionType = $currentSettings.DefaultInboundAction.GetType()
  $restoreEnabled = ConvertTo-BackupSettingValue $backup.Enabled $booleanType
  $restoreInbound = ConvertTo-BackupSettingValue $backup.DefaultInboundAction $actionType
  $restoreOutbound = ConvertTo-BackupSettingValue $backup.DefaultOutboundAction $actionType
  $restoreLoopback = ConvertTo-BackupSettingValue $backup.LoopbackEnabled $booleanType
  $restoreMerge = ConvertTo-BackupSettingValue $backup.AllowHostPolicyMerge $booleanType
  Set-NetFirewallHyperVVMSetting -Name $creatorId `
    -Enabled $restoreEnabled `
    -DefaultInboundAction $restoreInbound `
    -DefaultOutboundAction $restoreOutbound `
    -LoopbackEnabled $restoreLoopback `
    -AllowHostPolicyMerge $restoreMerge
  $restored = Get-NetFirewallHyperVVMSetting -PolicyStore ActiveStore -Name $creatorId
  if ($restored.Enabled.ToString() -ne $restoreEnabled -or
      $restored.DefaultInboundAction.ToString() -ne $restoreInbound -or
      $restored.DefaultOutboundAction.ToString() -ne $restoreOutbound -or
      $restored.LoopbackEnabled.ToString() -ne $restoreLoopback -or
      $restored.AllowHostPolicyMerge.ToString() -ne $restoreMerge) {
    throw 'Firewall settings did not match the saved backup. The backup has been retained.'
  }
  Remove-Item -LiteralPath $backupPath -Force
  Write-Output 'Removed only the Aster egress rules and restored the saved WSL Hyper-V firewall settings.'
  exit 0
}

$settings = Get-NetFirewallHyperVVMSetting -PolicyStore ActiveStore -Name $creatorId
if ($null -eq $settings -or $settings.Enabled -ne $true) {
  throw 'Hyper-V Firewall is not enabled for WSL. No firewall policy was changed.'
}
$wslDistributions = & wsl.exe --list --verbose
if ($LASTEXITCODE -ne 0) { throw 'Could not enumerate WSL distributions. No firewall policy was changed.' }
Write-Output 'This policy is shared by WSL distributions using the WSL VM creator ID. Current distributions are:'
$wslDistributions | ForEach-Object { Write-Output $_ }
if ($settings.AllowHostPolicyMerge -ne $true) {
  throw 'WSL host-policy merging is already disabled. The script will not change or bypass the existing host policy.'
}
$confirmation = Read-Host 'This changes WSL2 networking for every distribution above. Type APPLY to continue'
if ($confirmation -cne 'APPLY') { throw 'Confirmation was not entered. No firewall policy was changed.' }
$unrelatedOutboundAllows = @(Get-NetFirewallHyperVRule -VMCreatorId $creatorId |
  Where-Object { $_.Enabled -eq 'True' -and $_.Direction -eq 'Outbound' -and
    $_.Action -eq 'Allow' -and $_.Name -ne $hyperVRuleName })
if ($unrelatedOutboundAllows.Count -gt 0) {
  throw 'An unrelated WSL outbound allow rule exists. Review it before applying the Aster egress policy. No firewall policy was changed.'
}
$unreviewedInboundAllows = @(Get-NetFirewallHyperVRule -VMCreatorId $creatorId |
  Where-Object { $_.Enabled -eq 'True' -and $_.Direction -eq 'Inbound' -and
    $_.Action -eq 'Allow' -and -not (Test-WslCoreInboundRule $_) })
if ($unreviewedInboundAllows.Count -gt 0) {
  throw 'An unreviewed WSL inbound allow rule exists. Review it before applying the Aster isolation policy. No firewall policy was changed.'
}
$preservedWslCoreRules = @(Get-NetFirewallHyperVRule -VMCreatorId $creatorId |
  Where-Object { $_.Enabled -eq 'True' -and $_.Direction -eq 'Inbound' -and
    $_.Action -eq 'Allow' -and (Test-WslCoreInboundRule $_) })
Write-Output "Preserving $($preservedWslCoreRules.Count) exact WSL Core ICMP/mDNS rules; all other inbound allows are rejected."
$adapter = Get-WslAdapter
$oldHyperRule = @(Get-NetFirewallHyperVRule -VMCreatorId $creatorId | Where-Object { $_.Name -eq $hyperVRuleName })
$oldHostRule = @(Get-NetFirewallRule -PolicyStore ActiveStore -Name $hostRuleName -ErrorAction SilentlyContinue)
if (($oldHyperRule.Count -gt 0 -or $oldHostRule.Count -gt 0) -and
    -not (Test-Path -LiteralPath $backupPath -PathType Leaf)) {
  throw 'A firewall rule already uses an Aster-reserved name but no ownership backup exists. Review it manually. No firewall policy was changed.'
}
if (Test-Path -LiteralPath $backupPath -PathType Leaf) {
  $existingBackup = Get-Content -LiteralPath $backupPath -Raw | ConvertFrom-Json
  $backupProperties = @($existingBackup.PSObject.Properties.Name)
  if ($existingBackup.Version -ne 2 -or $existingBackup.VMCreatorId -ne $creatorId -or
      $backupProperties -notcontains 'CreatedHyperVRule' -or
      $backupProperties -notcontains 'CreatedHostRule' -or
      $backupProperties -notcontains 'HostAddress' -or
      $backupProperties -notcontains 'HostNetwork' -or
      $backupProperties -notcontains 'HostInterface' -or
      $backupProperties -notcontains 'GatewayPort' -or
      $existingBackup.CreatedHyperVRule -ne $true -or $existingBackup.CreatedHostRule -ne $true) {
    throw 'The existing backup has no verified Aster rule ownership metadata. Review it manually. No firewall policy was changed.'
  }
  if ($existingBackup.HostAddress -ne $adapter.Address -or
      $existingBackup.HostNetwork -ne $adapter.Network -or
      $existingBackup.HostInterface -ne $adapter.Alias -or
      [int]$existingBackup.GatewayPort -ne $port) {
    throw 'The WSL adapter changed since the saved policy. Roll back first, then review and reapply. No changes were made.'
  }
  if ($oldHyperRule.Count -gt 0 -and -not (Test-AsterHyperVRule $oldHyperRule[0] $adapter.Address $port)) {
    throw 'The existing Aster Hyper-V rule has unexpected settings. Roll back or review it manually. No firewall policy was changed.'
  }
  if ($oldHostRule.Count -gt 0 -and -not (Test-AsterHostRule $oldHostRule[0] $adapter $port)) {
    throw 'The existing Aster host rule has unexpected settings. Roll back or review it manually. No firewall policy was changed.'
  }
}

$backupCreatedByThisRun = $false
if (-not (Test-Path -LiteralPath $backupPath -PathType Leaf)) {
  New-Item -ItemType Directory -Path $backupDirectory -Force | Out-Null
  [pscustomobject]@{
    Version = 2
    VMCreatorId = $creatorId
    CreatedHyperVRule = $true
    CreatedHostRule = $true
    HostAddress = $adapter.Address
    HostNetwork = $adapter.Network
    HostInterface = $adapter.Alias
    GatewayPort = $port
    Enabled = $settings.Enabled
    DefaultInboundAction = $settings.DefaultInboundAction
    DefaultOutboundAction = $settings.DefaultOutboundAction
    LoopbackEnabled = $settings.LoopbackEnabled
    AllowHostPolicyMerge = $settings.AllowHostPolicyMerge
  } | ConvertTo-Json | Set-Content -LiteralPath $backupPath -Encoding UTF8
  $backupCreatedByThisRun = $true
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
    -LoopbackEnabled False

  Write-Output "Applied WSL-only outbound block and gateway exception on $($adapter.Address):$port."
  Write-Output "The host inbound rule is limited to $($adapter.Network) on interface $($adapter.Alias)."
  Write-Output 'All WSL distributions using this VM creator are affected. Outbound WSL traffic is blocked except for the single gateway rule.'
  Write-Output "Rollback command: Set-ExecutionPolicy -Scope Process Bypass -Force; & '$PSCommandPath' -Rollback"
}
catch {
  $applyError = $_
  if ($createdHostRule) {
    $createdRules = @(Get-NetFirewallRule -PolicyStore ActiveStore -Name $hostRuleName -ErrorAction SilentlyContinue)
    if ($createdRules.Count -ne 1 -or -not (Test-AsterHostRule $createdRules[0] $adapter $port)) {
      throw "Firewall application failed. The host rule changed during application, so it was preserved. The backup remains at $backupPath. Original error: $applyError"
    }
    $createdRules | Remove-NetFirewallRule -ErrorAction Stop
  }
  if ($createdHyperRule) {
    $createdRules = @(Get-NetFirewallHyperVRule -VMCreatorId $creatorId |
      Where-Object { $_.Name -eq $hyperVRuleName })
    if ($createdRules.Count -ne 1 -or -not (Test-AsterHyperVRule $createdRules[0] $adapter.Address $port)) {
      throw "Firewall application failed. The Hyper-V rule changed during application, so it was preserved. The backup remains at $backupPath. Original error: $applyError"
    }
    $createdRules | Remove-NetFirewallHyperVRule -ErrorAction Stop
  }
  if (@(Get-NetFirewallRule -PolicyStore ActiveStore -Name $hostRuleName -ErrorAction SilentlyContinue).Count -gt 0 -or
      @(Get-NetFirewallHyperVRule -VMCreatorId $creatorId | Where-Object { $_.Name -eq $hyperVRuleName }).Count -gt 0) {
    throw "Firewall application failed and its new rules could not be removed. The backup remains at $backupPath. Original error: $applyError"
  }
  $backup = Get-Content -LiteralPath $backupPath -Raw | ConvertFrom-Json
  $booleanType = $settings.Enabled.GetType()
  $actionType = $settings.DefaultInboundAction.GetType()
  $restoreEnabled = ConvertTo-BackupSettingValue $backup.Enabled $booleanType
  $restoreInbound = ConvertTo-BackupSettingValue $backup.DefaultInboundAction $actionType
  $restoreOutbound = ConvertTo-BackupSettingValue $backup.DefaultOutboundAction $actionType
  $restoreLoopback = ConvertTo-BackupSettingValue $backup.LoopbackEnabled $booleanType
  $restoreMerge = ConvertTo-BackupSettingValue $backup.AllowHostPolicyMerge $booleanType
  Set-NetFirewallHyperVVMSetting -Name $creatorId `
    -Enabled $restoreEnabled `
    -DefaultInboundAction $restoreInbound `
    -DefaultOutboundAction $restoreOutbound `
    -LoopbackEnabled $restoreLoopback `
    -AllowHostPolicyMerge $restoreMerge
  $restored = Get-NetFirewallHyperVVMSetting -PolicyStore ActiveStore -Name $creatorId
  if ($restored.Enabled.ToString() -ne $restoreEnabled -or
      $restored.DefaultInboundAction.ToString() -ne $restoreInbound -or
      $restored.DefaultOutboundAction.ToString() -ne $restoreOutbound -or
      $restored.LoopbackEnabled.ToString() -ne $restoreLoopback -or
      $restored.AllowHostPolicyMerge.ToString() -ne $restoreMerge) {
    throw "Firewall application failed and restoration could not be verified. The backup remains at $backupPath. Original error: $applyError"
  }
  if ($backupCreatedByThisRun) { Remove-Item -LiteralPath $backupPath -Force }
  throw $applyError
}
