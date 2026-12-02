param([string]$BaseUrl = 'http://127.0.0.1:8000')

$ErrorActionPreference = 'Stop'
$base = $BaseUrl.TrimEnd('/')
function Send-Json($Path, $Body) {
    Invoke-RestMethod -Method Post -Uri "$base$Path" -ContentType 'application/json' `
        -Body ($Body | ConvertTo-Json -Depth 8)
}

$entity = 'Phase 3 demo server ' + [guid]::NewGuid().ToString('N')
$common = @{
    entity = $entity; predicate = 'uses_python_version'; context = 'production'
    valid_from = '2026-11-25T00:00:00Z'
}
$first = Send-Json '/api/v1/memories' ($common + @{
    value = '3.10'; source = @{ source_id = "$entity-inventory"; name = 'Inventory';
                               kind = 'document'; evidence = 'Production runs Python 3.10.' }
})
$candidate = $common + @{
    value = '3.12'; source = @{ source_id = "$entity-deployment"; name = 'Deployment log';
                               kind = 'log'; evidence = 'Production runs Python 3.12.' }
}
$preview = Send-Json '/api/v1/conflicts/preview' $candidate
if ($preview.comparisons[0].outcome -ne 'disputed') { throw 'Expected a disputed comparison.' }
$second = Send-Json '/api/v1/memories' $candidate
$path = '/api/v1/conflicts/disputes'
$dispute = Send-Json $path @{ claim_ids = @($first.claim_id, $second.claim_id) }
$retry = Send-Json $path @{ claim_ids = @($second.claim_id, $first.claim_id) }
$saved = Invoke-RestMethod "$base$path/$($dispute.dispute_id)"
if ($dispute.dispute_id -ne $retry.dispute_id -or $dispute.recorded_at -ne $retry.recorded_at -or
    $saved.outcome -ne 'disputed' -or $saved.claims.Count -ne 2 -or
    $saved.claims.source.name -notcontains 'Inventory' -or
    $saved.claims.source.name -notcontains 'Deployment log') {
    throw 'Expected one durable dispute with the original timestamp and both sources.'
}
$saved | ConvertTo-Json -Depth 8
