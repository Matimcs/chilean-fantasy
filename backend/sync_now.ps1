param(
  [Parameter(Mandatory=$true)][string]$AdminKey,
  [Parameter(Mandatory=$true)][int]$Round,
  [Parameter(Mandatory=$false)][string]$BaseUrl = 'http://127.0.0.1:8080'
)

$base = "$BaseUrl/v1/admin/sync/all"
$qs = @{
  players_pages    = 2
  next_fixtures    = 60
  round_for_prices = $Round
}

$query = ($qs.GetEnumerator() | ForEach-Object { "$($_.Key)=$($_.Value)" }) -join '&'
$url = "$base`?$query"

$headers = @{ 'X-Admin-Key' = $AdminKey }

Write-Host "POST $url"
Invoke-RestMethod -Method Post -Uri $url -Headers $headers | ConvertTo-Json -Depth 8

