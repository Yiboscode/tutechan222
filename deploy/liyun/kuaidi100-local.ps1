# Windows PowerShell. Import from the owner's previous configuration or load it into
# the current terminal for an explicitly selected, authorized logistics integration.
[CmdletBinding(DefaultParameterSetName='Check')]
param(
    [Parameter(Mandatory,ParameterSetName='Import')][string]$ImportJson,
    [Parameter(ParameterSetName='Check')][switch]$Check,
    [Parameter(Mandatory,ParameterSetName='Enable')][switch]$EnableForProcess,
    [Parameter(Mandatory,ParameterSetName='Disable')][switch]$DisableForProcess
)
Set-StrictMode -Version Latest
$ErrorActionPreference='Stop'
if ($env:OS -ne 'Windows_NT') {throw 'Requires Windows user-bound encryption.'}
$container=Join-Path ([Environment]::GetFolderPath('LocalApplicationData')) 'LiyunZhenPin'
$store=Join-Path $container 'kuaidi100-v1.protected'
if ($DisableForProcess) {
    [Environment]::SetEnvironmentVariable('KUAIDI100_CUSTOMER',$null,'Process')
    [Environment]::SetEnvironmentVariable('KUAIDI100_KEY',$null,'Process')
    $env:MALL_LOGISTICS_PROVIDER='mock'
    Write-Output 'Logistics reset to mock in this console.'
    return
}
function Test-LiyunDeliverySettings($Config) {
    $valid=$Config.KUAIDI100_CUSTOMER -cmatch '^[A-Za-z0-9_-]{8,96}$' -and
        $Config.KUAIDI100_KEY -cmatch '^[A-Za-z0-9_-]{6,96}$'
    if (-not $valid) { throw 'Invalid logistics configuration.' }
}
function Read-LiyunLocalDeliverySettings([string]$FileName) {
    $secret=ConvertTo-SecureString ([IO.File]::ReadAllText($FileName))
    $buffer=[Runtime.InteropServices.Marshal]::SecureStringToBSTR($secret)
    try {
        $decoded=[Runtime.InteropServices.Marshal]::PtrToStringBSTR($buffer) | ConvertFrom-Json
        Test-LiyunDeliverySettings $decoded
        return $decoded
    } finally {
        [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($buffer)
        $secret.Dispose()
    }
}
if ($PSCmdlet.ParameterSetName -eq 'Import') {
    try {
        $src=Get-Item -LiteralPath $ImportJson
        if ($src.Extension -ne '.json' -or $src.Length -gt 2MB) {throw 'Invalid input.'}
        $changes=([IO.File]::ReadAllText($src.FullName) | ConvertFrom-Json).config_changes
        $selected=@{KUAIDI100_CUSTOMER=$changes.KUAIDI100_CUSTOMER;KUAIDI100_KEY=$changes.KUAIDI100_KEY}
        Test-LiyunDeliverySettings $selected
        $protected=ConvertTo-SecureString ($selected|ConvertTo-Json -Compress) -AsPlainText -Force
        [void][IO.Directory]::CreateDirectory($container)
        $next=Join-Path $container ([IO.Path]::GetRandomFileName())
        try {
            [IO.File]::WriteAllText($next,(ConvertFrom-SecureString $protected))
            $roundTrip=Read-LiyunLocalDeliverySettings $next
            if ($roundTrip.KUAIDI100_CUSTOMER -cne $selected.KUAIDI100_CUSTOMER -or
                $roundTrip.KUAIDI100_KEY -cne $selected.KUAIDI100_KEY) {throw 'Local verification failed.'}
            if ([IO.File]::Exists($store)) {
                $current=Read-LiyunLocalDeliverySettings $store
                if ($current.KUAIDI100_CUSTOMER -cne $selected.KUAIDI100_CUSTOMER -or
                    $current.KUAIDI100_KEY -cne $selected.KUAIDI100_KEY) {throw 'Different existing profile.'}
            } else { [IO.File]::Move($next,$store) }
        } finally {
            $protected.Dispose()
            if ([IO.File]::Exists($next)) { [IO.File]::Delete($next) }
        }
    } catch {
        throw 'Local import failed. Check the source file, Windows profile, or existing configuration. No values displayed.'
    }
}
try { $checked=Read-LiyunLocalDeliverySettings $store }
catch {throw 'No readable local configuration for this Windows user. Import the approved configuration first.'}
if ($EnableForProcess) {
    $env:KUAIDI100_CUSTOMER=$checked.KUAIDI100_CUSTOMER
    $env:KUAIDI100_KEY=$checked.KUAIDI100_KEY
    $env:MALL_LOGISTICS_PROVIDER='kuaidi100'
    Write-Output 'Kuaidi100 enabled in the current console only. Carrier lookups may be billable.'
} else {
    Write-Output 'Kuaidi100 configuration passed the local encrypted round trip. No requests sent or environment changes made.'
}
