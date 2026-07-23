param(
    [string]$Title = "Claude Code",
    [string]$Message = ""
)

Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing

$icon = New-Object System.Windows.Forms.NotifyIcon
$icon.Icon = [System.Drawing.SystemIcons]::Information
$icon.Visible = $true
$icon.ShowBalloonTip(8000, $Title, $Message, [System.Windows.Forms.ToolTipIcon]::Info)

# NotifyIcon must stay alive for the balloon/toast to remain on screen.
Start-Sleep -Seconds 8
$icon.Dispose()
