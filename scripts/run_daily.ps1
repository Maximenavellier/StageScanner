# Exécution quotidienne du scanner de stages & alternances Data Analyst (2027)
$ErrorActionPreference = "Stop"

$ProjectDir = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectDir

$LogDir = Join-Path $ProjectDir "logs"
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
$LogFile = Join-Path $LogDir ("scan_" + (Get-Date -Format "yyyy-MM-dd") + ".log")

$PythonExe = Join-Path $ProjectDir ".venv\Scripts\python.exe"
if (-not (Test-Path $PythonExe)) {
    $PythonExe = "python"
}

"=== Début du scan : $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') ===" | Out-File -FilePath $LogFile -Append -Encoding utf8

# Vérification connexion internet avec retry pendant 30s (utile au réveil de veille Windows)
$MaxWaitSeconds = 30
$RetryInterval = 5
$Elapsed = 0
$Connected = $false

while ($Elapsed -le $MaxWaitSeconds) {
    try {
        $tcp = New-Object System.Net.Sockets.TcpClient
        $iar = $tcp.BeginConnect("1.1.1.1", 443, $null, $null)
        if ($iar.AsyncWaitHandle.WaitOne(2000, $false)) {
            $tcp.EndConnect($iar)
            $tcp.Close()
            $Connected = $true
            break
        }
        $tcp.Close()
    } catch {
        # Réseau pas encore prêt
    }
    if ($Elapsed -ge $MaxWaitSeconds) {
        break
    }
    "Réseau indisponible, nouvelle tentative dans ${RetryInterval}s ($Elapsed/${MaxWaitSeconds}s)..." | Out-File -FilePath $LogFile -Append -Encoding utf8
    Start-Sleep -Seconds $RetryInterval
    $Elapsed += $RetryInterval
}

if (-not $Connected) {
    "ERREUR : Pas de connexion internet après ${MaxWaitSeconds}s. Scan annulé proprement." | Out-File -FilePath $LogFile -Append -Encoding utf8
    exit 0
}

& $PythonExe -m src.main *>> $LogFile
& $PythonExe -m src.kit_generator --send-approved *>> $LogFile
& $PythonExe -m src.mail_tracker *>> $LogFile
"=== Fin du scan (exit $LASTEXITCODE) : $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') ===" | Out-File -FilePath $LogFile -Append -Encoding utf8
