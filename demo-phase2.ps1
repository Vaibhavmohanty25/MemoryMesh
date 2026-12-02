param([string]$BaseUrl = 'http://127.0.0.1:8000')

$ErrorActionPreference = 'Stop'
$base = $BaseUrl.TrimEnd('/')
function Send-Claim($Path, $Body) {
    Invoke-RestMethod -Method Post -Uri "$base$Path" -ContentType 'application/json' `
        -Body ($Body | ConvertTo-Json -Depth 8)
}

$entity = 'Phase 2 demo server ' + [guid]::NewGuid().ToString('N')
$common = @{ entity = $entity; predicate = 'uses_python_version' }
$stored = Send-Claim '/api/v1/memories' ($common + @{
    value = '3.10'; context = 'production'
    valid_from = '2026-11-01T00:00:00Z'; valid_to = '2026-11-25T00:00:00Z'
    source = @{ source_id = "$entity-baseline"; name = 'Original inventory'; kind = 'document' }
})

$cases = @(
    @{ name = 'Migration'; context = 'production'; start = '2026-11-25T00:00:00Z';
       outcome = 'different_time'; evidence = 'Deployment log records a November 25 migration.' }
    @{ name = 'Development'; context = 'development'; start = '2026-11-01T00:00:00Z';
       outcome = 'different_context'; evidence = 'Development inventory lists Python 3.12.' }
    @{ name = 'Dispute'; context = 'production'; start = '2026-11-10T00:00:00Z';
       outcome = 'disputed'; evidence = 'A second production inventory reports Python 3.12.' }
)

foreach ($case in $cases) {
    $result = Send-Claim '/api/v1/conflicts/preview' ($common + @{
        value = '3.12'; context = $case.context; valid_from = $case.start
        source = @{ source_id = "$entity-$($case.name)"; name = $case.name; kind = 'document';
                    evidence = $case.evidence }
    })
    $match = $result.comparisons[0]
    if ($result.comparisons.Count -ne 1 -or $result.has_more -or
        $match.existing.claim_id -ne $stored.claim_id -or $match.outcome -ne $case.outcome) {
        throw "Unexpected preview result for $($case.name)."
    }
    Write-Host "$($case.name) -> $($match.outcome)"
    Write-Host "  $($match.reason)"
    Write-Host "  Sources: $($match.existing.source.name) and $($result.candidate.source.name)"
}

$encodedEntity = [uri]::EscapeDataString($entity)
$response = Invoke-RestMethod "$base/api/v1/memories?entity=$encodedEntity"
$claims = @($response)
if ($claims.Count -ne 1 -or $claims[0].claim_id -ne $stored.claim_id) {
    throw 'Preview should leave the original claim as the only stored claim.'
}
Write-Host "Verified all three previews. Only the baseline claim was saved."
Write-Host "Demo entity: $entity"
