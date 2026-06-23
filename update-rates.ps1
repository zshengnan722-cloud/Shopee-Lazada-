$ErrorActionPreference = "Stop"
$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$outputFile = Join-Path $scriptDir "rates.json"
$currencies = @("USD", "PHP", "SGD", "MYR", "THB", "VND", "BRL")
$data = $null

try {
    $json = Invoke-RestMethod -Uri "https://api.exchangerate-api.com/v4/latest/CNY" -TimeoutSec 30
    $rates = @{}
    foreach ($code in $currencies) {
        if ($json.rates.$code) { $rates[$code] = [double]$json.rates.$code }
    }
    if ($rates.Count -ge 5) {
        $updated = if ($json.time_last_updated) {
            [DateTimeOffset]::FromUnixTimeSeconds([long]$json.time_last_updated).LocalDateTime.ToString("o")
        } else { (Get-Date).ToString("o") }
        $data = @{ rates = $rates; updated = $updated; source = "ExchangeRate-API" }
    }
} catch {
    Write-Host "ExchangeRate-API failed: $_"
}

if (-not $data) { Write-Error "Failed to fetch rates."; exit 1 }

$jsonText = $data | ConvertTo-Json -Depth 4
[System.IO.File]::WriteAllText($outputFile, $jsonText, [System.Text.UTF8Encoding]::new($false))
Write-Host "Rates updated -> $outputFile"
