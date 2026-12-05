param(
    [string]$BaseUrl = 'http://127.0.0.1:8000',
    [ValidateSet('semantic', 'keyword')][string]$Mode = 'semantic'
)

$ErrorActionPreference = 'Stop'
$base = $BaseUrl.TrimEnd('/')
function Send-Json($Path, $Body) {
    Invoke-RestMethod -Method Post -Uri "$base$Path" -ContentType 'application/json' `
        -Body ($Body | ConvertTo-Json -Depth 8) -TimeoutSec 240
}

$entity = 'Phase 5 demo server ' + [guid]::NewGuid().ToString('N').Substring(0, 8)
$source = @{ source_id = "$entity-release"; name = 'Deployment note'; kind = 'log' }
$note = "On 2026-11-25, $entity upgraded from Python 3.10 to Python 3.12 in production."
$preview = Send-Json '/api/v1/memories/extract' @{ text = $note; source = $source }
if ($preview.drafts.Count -ne 2) { throw 'Expected two migration drafts.' }
$encoded = [uri]::EscapeDataString($entity)
$beforeSave = Invoke-RestMethod "$base/api/v1/memories?entity=$encoded"
if (@($beforeSave).Count -ne 0) { throw 'Extraction should not write to the database.' }
foreach ($draft in $preview.drafts) {
    $null = Send-Json '/api/v1/memories' $draft.claim
}
$null = Send-Json '/api/v1/memories' @{
    entity = $entity; predicate = 'backup_retention'; value = '30 days'; context = 'production'
    source = @{ source_id = "$entity-backups"; name = 'Backup policy'; kind = 'document' }
}
foreach ($date in @('2026-11-24', '2026-11-25')) {
    $expected = if ($date -eq '2026-11-24') { '3.10' } else { '3.12' }
    $answer = Send-Json '/api/v1/memories/ask' @{
        question = "What Python runtime version was $entity running on $date`?"
        entity = $entity; context = 'production'; mode = $Mode
    }
    if ($answer.mode -ne $Mode -or $answer.status -ne 'answered' -or
        $answer.evidence.Count -ne 1 -or $answer.evidence[0].value -ne $expected -or
        $answer.evidence[0].source.source_id -ne $source.source_id) {
        throw "Incorrect $Mode result for $date. $($answer.answer)"
    }
    Write-Host "$date -> Python $expected, cited source: $($answer.evidence[0].source.name)"
}
Write-Host "Verified draft review, $Mode ranking, history, and source evidence."
