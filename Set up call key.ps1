# Win+Alt+S starts Kettle even when he is closed: a small helper that starts when you sign in to Windows.
#   powershell -ExecutionPolicy Bypass -File "Set up call key.ps1"            switch it on
#   powershell -ExecutionPolicy Bypass -File "Set up call key.ps1" -Remove    switch it off again
param([switch]$Remove)

$ErrorActionPreference = 'Stop'
$name = 'Scout Call Key'
$python = Join-Path $PSScriptRoot '.venv\Scripts\pythonw.exe'
$helper = Join-Path $PSScriptRoot 'app\call_key.py'
$old = Get-ScheduledTask -TaskName $name -TaskPath '\' -ErrorAction SilentlyContinue
if ($old) {
    Stop-ScheduledTask -InputObject $old
    for ($i = 0; $i -lt 50; $i++) {  # until the old helper is really gone: a new one ends at once while it still sees another
        $still = $null
        if (![Threading.Mutex]::TryOpenExisting('Scout.CallKey', [ref]$still)) { break }
        $still.Dispose()
        Start-Sleep -Milliseconds 100
    }
}
if ($Remove) {
    if ($old) { Unregister-ScheduledTask -InputObject $old -Confirm:$false }
    return
}
foreach ($file in $python, $helper) { if (!(Test-Path -LiteralPath $file -PathType Leaf)) { throw "Missing: $file" } }

$account = [Security.Principal.WindowsIdentity]::GetCurrent().Name
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -Priority 5 `
    -MultipleInstances IgnoreNew -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 3 -RestartInterval ([TimeSpan]::FromMinutes(1))
Register-ScheduledTask -TaskName $name -TaskPath '\' -Force -Settings $settings `
    -Action (New-ScheduledTaskAction -Execute $python -Argument ('-B "{0}"' -f $helper) -WorkingDirectory $PSScriptRoot) `
    -Trigger (New-ScheduledTaskTrigger -AtLogOn -User $account) `
    -Principal (New-ScheduledTaskPrincipal -UserId $account -LogonType Interactive -RunLevel Limited) `
    -Description 'Waits for Win+Alt+S and starts Kettle (Scout), or calls him.' | Out-Null
Start-ScheduledTask -TaskName $name -TaskPath '\'
