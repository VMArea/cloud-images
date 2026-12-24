$script = Join-Path $PSScriptRoot '../../windows/files/scripts/evaluation.ps1'
$base = @{ Edition = 'ServerStandardEval'; Eval = $true; Status = 1; DaysLeft = 100; Ended = $false; Left = 5; PendingRestart = $false; ExtendedDaysAgo = $null }
$cases = @(
    @('far from the end', @{}, 'wait'), @('six days left', @{ DaysLeft = 6 }, 'wait'), @('five days left', @{ DaysLeft = 5 }, 'extend'),
    @('ended while switched off', @{ Status = 5; DaysLeft = 0; Ended = $true }, 'extend'), @('no extension left', @{ DaysLeft = 2; Left = 0 }, 'key'),
    @('extended, not restarted', @{ DaysLeft = 2; PendingRestart = $true }, 'restart'), @('extended, no effect', @{ DaysLeft = 2; ExtendedDaysAgo = 3 }, 'key'),
    @('next extension half a year later', @{ DaysLeft = 2; ExtendedDaysAgo = 175 }, 'extend'), @('not activated yet', @{ Status = 2; DaysLeft = 3 }, 'activate'),
    @('retail edition', @{ Edition = 'ServerStandard'; DaysLeft = 0 }, 'skip'), @('own key installed', @{ Eval = $false; DaysLeft = 0 }, 'skip')
)
$bad = 0
foreach ($c in $cases) {
    $f = $base.Clone(); foreach ($k in $c[1].Keys) { $f[$k] = $c[1][$k] }
    $got = & $script -DecideOnly -Facts $f
    if ($got -ne $c[2]) { $bad++; Write-Output "FAIL $($c[0]): $got, not $($c[2])" } else { Write-Output "ok   $($c[0]): $got" }
}
$errors = $null
foreach ($f in Get-ChildItem (Join-Path $PSScriptRoot '../../windows/files/scripts/*.ps1')) {
    [void][Management.Automation.Language.Parser]::ParseFile($f.FullName, [ref]$null, [ref]$errors)
    if ($errors) { $bad++; Write-Output "FAIL $($f.Name): $($errors[0])" }
}
exit $bad
