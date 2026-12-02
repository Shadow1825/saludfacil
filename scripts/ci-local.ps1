# CI local - SaludFacil (FASE 9)
#
# Ejecuta los mismos pasos del workflow .github/workflows/ci.yml desde Windows.
# Guarda la salida en docs/fase9/ci-local.log y un resumen en
# docs/fase9/ci-local-resumen.md.
#
# Uso:
#   powershell -ExecutionPolicy Bypass -File scripts/ci-local.ps1
#   powershell -ExecutionPolicy Bypass -File scripts/ci-local.ps1 -Full
#   powershell -ExecutionPolicy Bypass -File scripts/ci-local.ps1 -Full -KeepStack
#
# Por defecto: Ruff + pytest-cov + Vitest + build + builds Docker.
# Con -Full agrega E2E (Playwright) y SonarQube (RNF-08).

[CmdletBinding()]
param(
    [switch]$Full,
    [switch]$SkipDocker,
    [switch]$SkipE2E,
    [switch]$SkipSonar,
    [switch]$KeepStack
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$evidence = Join-Path $root "docs\fase9"
$log = Join-Path $evidence "ci-local.log"
$summaryPath = Join-Path $evidence "ci-local-resumen.md"
New-Item -ItemType Directory -Force -Path $evidence | Out-Null
if (Test-Path $log) { Remove-Item $log -Force }

$script:results = [System.Collections.Generic.List[object]]::new()

function Write-Log {
    param([string]$Message)
    Write-Host $Message
    Add-Content -Path $log -Value $Message -Encoding UTF8
}

function Invoke-Step {
    param(
        [string]$Name,
        [scriptblock]$Action
    )
    Write-Log ""
    Write-Log "=== $Name ==="
    $start = Get-Date
    # Windows PowerShell 5.1 convierte el stderr nativo en ErrorRecord; se
    # desactiva Stop solo durante el comando y se valida su exit code.
    # (El archivo se mantiene en ASCII para que PS 5.1 lo lea sin BOM).
    $previousEap = $ErrorActionPreference
    try {
        $ErrorActionPreference = "Continue"
        & $Action 2>&1 | ForEach-Object {
            $text = if ($_ -is [System.Management.Automation.ErrorRecord]) {
                $_.Exception.Message
            } else {
                "$_"
            }
            Write-Host $text
            Add-Content -Path $log -Value $text -Encoding UTF8
        }
    } finally {
        $ErrorActionPreference = $previousEap
    }
    $code = $LASTEXITCODE
    $elapsed = [math]::Round(((Get-Date) - $start).TotalSeconds, 1)
    $ok = ($code -eq 0)
    $script:results.Add([pscustomobject]@{ Step = $Name; Ok = $ok; Seconds = $elapsed })
    if ($ok) {
        Write-Log "OK: $Name ($elapsed s)"
    } else {
        Write-Log "FALLO: $Name (exit $code, $elapsed s)"
    }
    return $ok
}

$python = Join-Path $root "backend\.venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    $python = "python"
}

$failed = $false

# 1. Backend: lint y pruebas con cobertura.
if (-not (Invoke-Step "Ruff (backend y tests)" {
            Push-Location $root
            try { & $python -m ruff check backend tests --select E4,E7,E9,F }
            finally { Pop-Location }
        })) { $failed = $true }

if (-not (Invoke-Step "pytest + cobertura (umbral 70 %)" {
            Push-Location $root
            try {
                & $python -m pytest --cov=app --cov-report=term-missing `
                    --cov-report=xml:coverage.xml --cov-fail-under=70
            }
            finally { Pop-Location }
        })) { $failed = $true }

# 2. Frontend: instalacion reproducible, pruebas con cobertura y build.
if (-not (Invoke-Step "npm ci (frontend)" {
            Push-Location (Join-Path $root "frontend")
            try { & npm ci }
            finally { Pop-Location }
        })) { $failed = $true }

if (-not (Invoke-Step "Vitest + cobertura (frontend)" {
            Push-Location (Join-Path $root "frontend")
            try { & npm run test:coverage }
            finally { Pop-Location }
        })) { $failed = $true }

if (-not (Invoke-Step "Build de produccion (frontend)" {
            Push-Location (Join-Path $root "frontend")
            try { & npm run build }
            finally { Pop-Location }
        })) { $failed = $true }

# 3. Imagenes Docker.
if (-not $SkipDocker) {
    if (-not (Invoke-Step "Docker build backend" {
                Push-Location $root
                try { & docker build -t saludfacil-backend:local backend }
                finally { Pop-Location }
            })) { $failed = $true }

    if (-not (Invoke-Step "Docker build frontend" {
                Push-Location $root
                try { & docker build -t saludfacil-frontend:local --build-arg VITE_API_URL=/api frontend }
                finally { Pop-Location }
            })) { $failed = $true }
}

# 4. E2E completo contra el stack real.
if ($Full -and -not $SkipE2E) {
    $stackStarted = $false
    try {
        $envFile = Join-Path $root ".env"
        if (-not (Test-Path $envFile)) {
            Copy-Item (Join-Path $root ".env.example") $envFile
        }
        if (-not (Invoke-Step "Docker Compose up --build (E2E)" {
                    Push-Location $root
                    try { & docker compose up -d --build }
                    finally { Pop-Location }
                })) { throw "No se pudo levantar el stack." }
        $stackStarted = $true

        $ready = $false
        for ($i = 1; $i -le 60; $i++) {
            try {
                $health = Invoke-RestMethod -Uri "http://localhost:8000/api/health" -TimeoutSec 5
                $front = Invoke-WebRequest -Uri "http://localhost:3000/" -TimeoutSec 5 -UseBasicParsing
                if ($health.database -eq "ok" -and $front.StatusCode -eq 200) {
                    $ready = $true
                    break
                }
            } catch {
                Start-Sleep -Seconds 5
            }
        }
        if (-not $ready) { throw "El stack no quedo disponible." }

        if (-not (Invoke-Step "Seed de datos ficticios" {
                    Push-Location $root
                    try { & docker compose exec -T backend python -m app.seed }
                    finally { Pop-Location }
                })) { throw "No se pudo sembrar la base." }

        if (-not (Invoke-Step "Playwright E2E (3 navegadores + axe)" {
                    Push-Location (Join-Path $root "frontend")
                    try { & npx playwright test }
                    finally { Pop-Location }
                })) { $failed = $true }
    } catch {
        Write-Log "FALLO E2E: $_"
        $failed = $true
    } finally {
        if ($stackStarted -and -not $KeepStack) {
            Write-Log "Deteniendo el stack de desarrollo ..."
            Push-Location $root
            try { & docker compose down -v 2>&1 | Tee-Object -FilePath $log -Append }
            finally { Pop-Location }
        }
    }
}

# 5. SonarQube (RNF-08).
if ($Full -and -not $SkipSonar) {
    $sonarUp = $false
    try {
        $status = Invoke-RestMethod -Uri "http://localhost:9000/api/system/status" -TimeoutSec 5
        $sonarUp = ($status.status -eq "UP")
    } catch {
        $sonarUp = $false
    }
    if (-not $sonarUp) {
        if (-not (Invoke-Step "Levantar SonarQube" {
                    Push-Location $root
                    try { & docker compose -f docker-compose.sonar.yml up -d }
                    finally { Pop-Location }
                })) { $failed = $true }
    }
    if (-not (Invoke-Step "SonarQube: analisis y quality gate" {
                Push-Location $root
                try { & $python scripts/sonar_local.py }
                finally { Pop-Location }
            })) { $failed = $true }
}

# 6. Resumen.
$lines = @(
    "# CI local - resultado",
    "",
    "Generado: $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')",
    "",
    "| Paso | Resultado | Duracion |",
    "|------|-----------|----------|"
)
foreach ($item in $script:results) {
    $state = if ($item.Ok) { "OK" } else { "FALLO" }
    $lines += "| $($item.Step) | $state | $($item.Seconds) s |"
}
$lines += ""
$lines += if ($failed) { "**Resultado global: FALLO**" } else { "**Resultado global: OK**" }
$lines | Set-Content -Path $summaryPath -Encoding UTF8
Write-Log ""
Write-Log "Resumen: $summaryPath"

if ($failed) { exit 1 }
exit 0
