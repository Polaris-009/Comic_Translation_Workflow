param(
    [string]$Python = '3.12',
    [string]$IndexUrl = 'https://mirrors.aliyun.com/pypi/simple/'
)
$ErrorActionPreference = 'Stop'
$ocrProjectRoot = Split-Path -Parent (Split-Path -Parent (Split-Path -Parent $PSScriptRoot))
Push-Location -LiteralPath $ocrProjectRoot
try {
    $env:UV_NO_CONFIG = '1'
    $env:UV_CACHE_DIR = Join-Path $ocrProjectRoot '.ocr/cache/uv'
    $env:UV_HTTP_TIMEOUT = '60'
    $env:UV_CONCURRENT_DOWNLOADS = '4'
    New-Item -ItemType Directory -Force -Path '.ocr/logs' | Out-Null
    $ocrSetupStarted = [DateTimeOffset]::UtcNow
    if (-not (Test-Path -LiteralPath '.ocr/venv/Scripts/python.exe')) {
        & uv --no-config venv --python $Python '.ocr/venv'
        if ($LASTEXITCODE -ne 0) { throw 'Could not create OCR environment' }
    }
    & uv --no-config pip install --python '.ocr/venv/Scripts/python.exe' --index-url $IndexUrl -r (Join-Path $PSScriptRoot 'requirements.lock.txt')
    if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed' }
    & '.ocr/venv/Scripts/python.exe' (Join-Path $PSScriptRoot 'download_models.py')
    if ($LASTEXITCODE -ne 0) { throw 'Model download failed' }
    & '.ocr/venv/Scripts/python.exe' -c 'import paddle; paddle.utils.run_check()'
    if ($LASTEXITCODE -ne 0) { throw 'Runtime check failed' }
    [pscustomobject]@{
        StartedUtc = $ocrSetupStarted.ToString('o')
        FinishedUtc = [DateTimeOffset]::UtcNow.ToString('o')
        ElapsedSeconds = ([DateTimeOffset]::UtcNow-$ocrSetupStarted).TotalSeconds
        DependencyIndex = $IndexUrl
    } | ConvertTo-Json | Set-Content -LiteralPath '.ocr/logs/last_setup.json' -Encoding utf8
} finally {
    Pop-Location
}
