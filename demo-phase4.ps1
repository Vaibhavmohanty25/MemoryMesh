param([string]$BaseUrl = 'http://127.0.0.1:8000')

$ErrorActionPreference = 'Stop'
$base = $BaseUrl.TrimEnd('/')
function Send-Json($Method, $Path, $Body) {
    Invoke-RestMethod -Method $Method -Uri "$base$Path" -ContentType 'application/json' `
        -Body ($Body | ConvertTo-Json -Depth 8)
}

$entity = 'Phase 4 demo server ' + [guid]::NewGuid().ToString('N')
$common = @{ entity = $entity; predicate = 'uses_python_version'; context = 'production' }
$effective = '2026-11-25T00:00:00Z'
$old = Send-Json Post '/api/v1/memories' ($common + @{
    value = '3.10'; valid_from = '2026-11-01T00:00:00Z'; valid_to = '2026-12-10T00:00:00Z'
    source = @{ source_id = "$entity-inventory"; name = 'Inventory'; kind = 'document';
                evidence = 'The old inventory listed Python 3.10.' }
})
$new = Send-Json Post '/api/v1/memories' ($common + @{
    value = '3.12'; valid_from = $effective
    source = @{ source_id = "$entity-deployment"; name = 'Deployment log'; kind = 'log';
                evidence = 'Python 3.12 deployed on November 25.' }
})
$dispute = Send-Json Post '/api/v1/conflicts/disputes' @{ claim_ids = @($old.claim_id, $new.claim_id) }
$path = "/api/v1/conflicts/disputes/$($dispute.dispute_id)/resolution"
$decision = @{ winner_claim_id = $new.claim_id; effective_at = $effective;
               reason = 'The deployment log confirms when Python 3.12 went live.' }
$audit = Send-Json Put $path $decision
$retry = Send-Json Put $path $decision
$saved = Invoke-RestMethod "$base$path"
if ($saved.superseded_claim_id -ne $old.claim_id -or $saved.winner_claim_id -ne $new.claim_id -or
    ([datetimeoffset]$saved.previous_valid_to) -ne ([datetimeoffset]$old.valid_to) -or
    $saved.recorded_at -ne $audit.recorded_at -or $saved.recorded_at -ne $retry.recorded_at) {
    throw 'Resolution audit did not match the original decision.'
}

$encoded = [uri]::EscapeDataString($entity)
$query = "$base/api/v1/memories?entity=$encoded&context=production"
$before = Invoke-RestMethod "$query&as_of=2026-11-24T23%3A59%3A59Z"
$after = Invoke-RestMethod "$query&as_of=2026-11-25T00%3A00%3A00Z"
$historical = Invoke-RestMethod "$base/api/v1/memories/$($old.claim_id)"
if (@($before).Count -ne 1 -or $before[0].value -ne '3.10' -or
    @($after).Count -ne 1 -or $after[0].value -ne '3.12' -or
    $historical.source.evidence -ne $old.source.evidence -or
    ([datetimeoffset]$historical.valid_to) -ne [datetimeoffset]::Parse($effective)) {
    throw 'Historical lookup or source preservation failed.'
}

Write-Host 'Before migration: Python 3.10'
Write-Host 'At migration:     Python 3.12'
Write-Host "Verified retained evidence and resolution audit for dispute $($dispute.dispute_id)."
