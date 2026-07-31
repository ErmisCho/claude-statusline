param(
    [string]$Title = "Claude Code",
    [string]$Message = "",
    [double]$AtEpoch = 0,   # wait until this Unix time before showing the toast
    [string]$Once = ""      # named-mutex key: only the first waiter with this key toasts
)

# Every open Claude Code session arms its own waiter, so dedupe across
# processes: first one to take the mutex owns the toast, the rest exit now.
# An abandoned mutex (previous waiter killed) throws, and that hand-off is
# exactly what we want -- catch it and take over.
if ($Once) {
    $mutex = New-Object System.Threading.Mutex($false, "Local\$Once")
    try {
        if (-not $mutex.WaitOne(0)) { exit }
    } catch [System.Threading.AbandonedMutexException] {
    }
}

if ($AtEpoch -gt 0) {
    $wait = $AtEpoch - [DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
    if ($wait -gt 0) { Start-Sleep -Seconds $wait }
}

Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing

$icon = New-Object System.Windows.Forms.NotifyIcon
$icon.Icon = [System.Drawing.SystemIcons]::Information
$icon.Visible = $true
$icon.ShowBalloonTip(8000, $Title, $Message, [System.Windows.Forms.ToolTipIcon]::Info)

# NotifyIcon must stay alive for the balloon/toast to remain on screen.
Start-Sleep -Seconds 8
$icon.Dispose()
