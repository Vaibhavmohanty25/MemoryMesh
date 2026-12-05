param([string]$BaseUrl = 'http://127.0.0.1:8000')

$ErrorActionPreference = 'Stop'
$base = $BaseUrl.TrimEnd('/')
function Send-Json($Method, $Path, $Body) {
    Invoke-RestMethod -Method $Method -Uri "$base$Path" -ContentType 'application/json' `
        -Body ($Body | ConvertTo-Json -Depth 8)
}

$name = 'Phase 6 demo ' + [guid]::NewGuid().ToString('N').Substring(0, 8)
$effective = '2026-11-25T00:00:00Z'
$common = @{ entity = "$name server"; predicate = 'uses_python_version'; context = 'production' }
$old = Send-Json Post '/api/v1/memories' ($common + @{
    value = '3.10'; valid_from = '2026-11-01T00:00:00Z'
    source = @{ source_id = "$name-inventory"; name = 'Inventory'; kind = 'document' }
})
$new = Send-Json Post '/api/v1/memories' ($common + @{
    value = '3.12'; valid_from = $effective
    source = @{ source_id = "$name-deployment"; name = 'Deployment log'; kind = 'log' }
})
$api = Send-Json Post '/api/v1/memories' @{
    entity = "$name API"; predicate = 'runtime_compatibility'; value = 'supported'
    source = @{ source_id = "$name-api"; name = 'Compatibility check'; kind = 'document' }
}
$dashboard = Send-Json Post '/api/v1/memories' @{
    entity = "$name dashboard"; predicate = 'api_compatibility'; value = 'supported'
    source = @{ source_id = "$name-dashboard"; name = 'Dashboard check'; kind = 'document' }
}
$null = Send-Json Put "/api/v1/memories/$($api.claim_id)/dependencies/$($old.claim_id)" `
    @{ reason = 'The compatibility check assumes Python 3.10.' }
$dashboardPath = "/api/v1/memories/$($dashboard.claim_id)/dependencies"
$null = Send-Json Put "$dashboardPath/$($api.claim_id)" `
    @{ reason = 'The dashboard relies on the API compatibility claim.' }
if ((Invoke-RestMethod "$base$dashboardPath").status -ne 'clear') {
    throw 'Expected no flags before the migration decision.'
}

$dispute = Send-Json Post '/api/v1/conflicts/disputes' @{ claim_ids = @($old.claim_id, $new.claim_id) }
$disputePath = "/api/v1/conflicts/disputes/$($dispute.dispute_id)"
$null = Send-Json Put "$disputePath/resolution" @{
    winner_claim_id = $new.claim_id; effective_at = $effective; reason = 'Confirmed runtime upgrade.'
}
$impact = Invoke-RestMethod "$base$disputePath/impact"
$flagged = Invoke-RestMethod "$base$dashboardPath"
$storedDashboard = Invoke-RestMethod "$base/api/v1/memories/$($dashboard.claim_id)"
$chain = @($dashboard.claim_id, $api.claim_id, $old.claim_id) -join ','
if ($impact.truncated -or $impact.affected.Count -ne 2 -or
    $impact.affected[0].claim_id -ne $api.claim_id -or
    $impact.affected[1].claim_id -ne $dashboard.claim_id -or
    $flagged.status -ne 'needs_review' -or ($flagged.flags[0].path -join ',') -ne $chain -or
    $storedDashboard.source.source_id -ne $dashboard.source.source_id -or
    $null -ne $storedDashboard.superseded_at) {
    throw 'Dependency impact or history check failed.'
}
Write-Host 'API compatibility: needs review (direct dependency on Python 3.10).'
Write-Host 'Dashboard compatibility: needs review (dashboard -> API -> Python 3.10).'
Write-Host "Verified both flags without changing the dependent claims. Dispute: $($dispute.dispute_id)"
