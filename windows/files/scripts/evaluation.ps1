# Runs once a day. Extends the evaluation of Windows Server with Microsoft's own command, slmgr.vbs /rearm,
# as often as Microsoft allows and no more. It never restarts the server and changes no other licence setting.
param([switch]$DecideOnly, $Facts)

$DaysBefore = 5
$Key = 'HKLM:\SOFTWARE\VMArea\Evaluation'
$Notice = 'C:\Users\Public\Desktop\Windows evaluation - please read.txt'

# Facts: Edition, Eval, Status (1 = active), DaysLeft, Ended, Left (extensions), PendingRestart, ExtendedDaysAgo
function Get-Decision($f) {
    if ($f.Edition -notlike '*Eval') { return 'skip' }
    if (-not $f.Eval) { return 'skip' }
    if ($f.PendingRestart) { return 'restart' }
    if ($f.Status -ne 1 -and -not $f.Ended) { return 'activate' }
    if (-not $f.Ended -and $f.DaysLeft -gt $DaysBefore) { return 'wait' }
    if ($f.Left -le 0) { return 'key' }
    if ($null -ne $f.ExtendedDaysAgo -and $f.ExtendedDaysAgo -lt 30) { return 'key' }
    return 'extend'
}
if ($DecideOnly) { return (Get-Decision $Facts) }

$ErrorActionPreference = 'Stop'
$howTo = @'
How to enter a licence key, in a command prompt that runs as administrator:

1. See which editions are possible:   DISM /online /Get-TargetEditions
2. Set the edition and your key:      DISM /online /Set-Edition:<edition> /ProductKey:<key> /AcceptEula
3. Restart the server when you are asked to.

A domain controller cannot be changed this way.
Microsoft's guide: https://learn.microsoft.com/windows-server/get-started/upgrade-conversion-options
'@

function Get-Product {
    Get-CimInstance SoftwareLicensingProduct -Filter "ApplicationID='55c92734-d682-4d71-983e-d6ec3f16059f' AND PartialProductKey IS NOT NULL" |
        Sort-Object { $_.Description -like '*EVAL*' } | Select-Object -First 1
}

function Get-Left($product) {
    $windows = (Get-CimInstance SoftwareLicensingService).RemainingWindowsReArmCount
    if ($null -eq $product.RemainingSkuReArmCount) { return [long]$windows }
    [math]::Min([long]$windows, [long]$product.RemainingSkuReArmCount)
}

function Write-Notice($id, $type, $text) {
    if (-not [Diagnostics.EventLog]::SourceExists('VMArea')) { New-EventLog -LogName Application -Source VMArea }
    $old = (Get-ItemProperty $Key -ErrorAction SilentlyContinue).LastEvent
    $today = (Get-Date).ToString('yyyy-MM-dd')
    if ($old -ne "$id $today") {
        Write-EventLog -LogName Application -Source VMArea -EventId $id -EntryType $type -Message $text
        Set-ItemProperty $Key LastEvent "$id $today"
    }
    Set-Content -Path $Notice -Value $text -Encoding UTF8
}

if (-not (Test-Path $Key)) { New-Item $Key -Force | Out-Null }
$state = Get-ItemProperty $Key
$product = Get-Product
if (-not $product) { exit 0 }
$boot = (Get-CimInstance Win32_OperatingSystem).LastBootUpTime.ToUniversalTime().ToString('yyyy-MM-ddTHH:mm')
$end = $product.EvaluationEndDate
$ended = $product.LicenseStatus -ne 1 -and $end -and $end.Year -gt 2000 -and $end -lt (Get-Date)
$ago = $null
if ($state.ExtendedAt) { $ago = ((Get-Date) - [datetime]::ParseExact($state.ExtendedAt, 'yyyy-MM-dd', $null)).TotalDays }
$left = Get-Left $product
$days = [math]::Floor($product.GracePeriodRemaining / 1440)
$decision = Get-Decision @{
    Edition = (Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion').EditionID
    Eval = $product.Description -like '*EVAL*'; Status = $product.LicenseStatus; DaysLeft = $days; Ended = $ended; Left = $left
    PendingRestart = ($state.ExtendedBoot -and $state.ExtendedBoot -eq $boot); ExtendedDaysAgo = $ago
}

$restartText = "The Windows evaluation was extended with Microsoft's own command. The extension only takes effect after a restart. Please restart this server soon, at a time that suits you. It is not restarted for you.`r`n"
switch ($decision) {
    'extend' {
        & "$env:SystemRoot\System32\cscript.exe" //nologo "$env:SystemRoot\System32\slmgr.vbs" /rearm | Out-Null
        $after = Get-Left (Get-Product)
        if ($LASTEXITCODE -ne 0 -or $after -ge $left) {
            Write-Notice 1003 Error "The Windows evaluation ends in $days day(s) and could not be extended. Extensions left: $after. Run slmgr.vbs /dlv to see the details, or enter a licence key.`r`n`r`n$howTo"
            exit 1
        }
        Set-ItemProperty $Key ExtendedBoot $boot
        Set-ItemProperty $Key ExtendedAt (Get-Date).ToString('yyyy-MM-dd')
        Write-Notice 1001 Warning "$restartText`r`nExtensions left after this one: $after"
    }
    'restart' { Write-Notice 1001 Warning "$restartText`r`nExtensions left after this one: $left" }
    'key' { Write-Notice 1002 Warning "The Windows evaluation $(if ($ended) { 'has ended' } else { "ends in $days day(s)" }) and cannot be extended again. This server now needs a licence key.`r`n`r`n$howTo" }
    'activate' { if ($days -le $DaysBefore) { Write-Notice 1004 Warning "Windows is not activated yet. Evaluation versions must be activated over the internet within the first 10 days. Check the network, then run: slmgr.vbs /ato`r`n" } }
    default { Remove-Item $Notice -Force -ErrorAction SilentlyContinue }
}
exit 0
