# Run explicitly to publish the collection web to feature/week1-huy.
$ErrorActionPreference = 'Stop'
function Invoke-Git {
    & git @args
    if ($LASTEXITCODE -ne 0) { throw 'Git failed; publishing stopped.' }
}
$source = Split-Path $PSScriptRoot -Parent
$files = @(
 '.env.example','render.yaml','sql/neon_schema.sql','docs/NEON_DEPLOYMENT.md',
 'scripts/migrate_to_neon.py','src/reviewguard/src_data/postgres.py','src/reviewguard/src_data/object_storage.py',
 'tests/conftest.py','tests/test_cloud_storage.py',
 '.gitignore','README.md','app/README.md','requirements.txt','pyproject.toml',
 'app/collection/shared.template','app/collection/shared.html',
 'app/collection/ReviewGuardVN_NhapNhanh.html','app/collection/README.md','app/collection/SHARED.md',
 'scripts/serve_annotation.py','scripts/migrate_collection_format.py','scripts/compare_review_images.py',
 'src/reviewguard/models/taxonomy.py','src/reviewguard/src_data/schema.py',
 'src/reviewguard/src_data/annotation_import.py','src/reviewguard/src_data/workbook_headers.py',
 'src/reviewguard/src_data/collection_store.py','src/reviewguard/src_data/media_store.py',
 'src/reviewguard/src_data/image_dedup.py','src/reviewguard/image_compare.py',
 'img_processed/image_compare.py','img_processed/README.md',
 'tests/test_shared_annotation.py','tests/test_image_processing.py',
 'docs/DATA_COLLECTION_WORKFLOW.md','docs/WEB_COLLECTION_CSV.md','docs/IMAGE_COLLECTION.md',
 'scripts/publish_collection_web.ps1'
)
foreach ($file in $files) {
    if (!(Test-Path -LiteralPath (Join-Path $source $file))) { throw "Missing file: $file" }
}
Push-Location $source
try {
    Invoke-Git fetch origin feature/week1-huy
    $stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
    $publish = Join-Path $env:USERPROFILE ".codex/worktrees/web-$stamp/NCKH_ReviewGuardVn"
    Invoke-Git worktree add -b "codex/web-$stamp" $publish origin/feature/week1-huy
    foreach ($file in $files) {
        $destination = Join-Path $publish $file
        New-Item -ItemType Directory -Path (Split-Path $destination) -Force | Out-Null
        Copy-Item -LiteralPath (Join-Path $source $file) -Destination $destination -Force
    }
    Set-Location $publish
    Invoke-Git add -- @files
    Invoke-Git diff --cached --stat
    & "$source/.venv/Scripts/python.exe" -m pytest -q tests/test_shared_annotation.py tests/test_image_processing.py tests/test_cloud_storage.py
    if ($LASTEXITCODE -ne 0) { throw 'Tests failed; no commit or push performed.' }
    & git diff --cached --quiet
    if ($LASTEXITCODE -eq 0) { Write-Output 'No changes to publish.'; return }
    if ($LASTEXITCODE -ne 1) { throw 'Unable to inspect staged changes.' }
    Invoke-Git commit -m 'Update media naming and reuse product images at 90 percent similarity'
    Invoke-Git push origin HEAD:refs/heads/feature/week1-huy
    Invoke-Git status --short
    Write-Output "Published from $publish"
} finally {
    Pop-Location
}
