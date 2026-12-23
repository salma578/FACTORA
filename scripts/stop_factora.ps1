$mongo = Get-Process -Name mongod -ErrorAction SilentlyContinue
$flask = Get-CimInstance Win32_Process |
    Where-Object {
        $_.CommandLine -match "backend\\app\.py" -and
        $_.CommandLine -match "python"
    }
$vite = Get-CimInstance Win32_Process |
    Where-Object {
        $_.CommandLine -match "vite" -and
        $_.CommandLine -match "127\.0\.0\.1"
    }

foreach ($process in $flask) {
    Stop-Process -Id $process.ProcessId -Force
}
foreach ($process in $vite) {
    Stop-Process -Id $process.ProcessId -Force
}

Write-Host "Stopped FACTORA Flask and Vite processes."
