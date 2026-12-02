# FASE 9 — GitHub Actions, CI/CD y SonarQube (RNF-08)

Esta fase convierte la plantilla de CI en un **pipeline real, reproducible y
verificado**. Todo lo que se declara aquí se ejecutó localmente con Docker y se
guardó como evidencia en esta misma carpeta; además, el pipeline quedó
**verificado en GitHub Actions** con los 6 jobs en éxito (ver sección 7).

## 1. Componentes entregados

| Componente | Archivo | Estado |
|------------|---------|--------|
| Pipeline de integración continua | `.github/workflows/ci.yml` | Implementado y **verificado en GitHub Actions** (corrida 46973804937, 6/6 jobs OK) |
| Pipeline de entrega continua | `.github/workflows/cd.yml` | Implementado; publica imágenes en GHCR; despliegue condicionado a infraestructura |
| Stack de producción | `docker-compose.prod.yml` | Validado con `docker compose config` |
| Plantilla de variables de producción | `.env.prod.example` | Incluida (sin secretos reales) |
| SonarQube local | `docker-compose.sonar.yml` | Verificado (contenedor `healthy`) |
| Configuración de SonarQube | `sonar-project.properties` | Verificada con análisis real |
| Script de análisis y quality gate | `scripts/sonar_local.py` | Verificado de punta a punta |
| Script de CI local | `scripts/ci-local.ps1` | Verificado de punta a punta |
| Guía de despliegue | `docs/fase9/despliegue.md` | Incluida |

## 2. Jobs del pipeline CI

`.github/workflows/ci.yml` se dispara en `push` (`main`, `develop`, `feature/**`),
`pull_request` y `workflow_dispatch`, con `concurrency` para cancelar corridas
obsoletas.

| Job | Pasos | Resultado local verificado |
|-----|-------|----------------------------|
| `backend` | Python 3.13, `pip install -r requirements-dev.txt`, Ruff, pytest + cobertura (umbral 70 %) | Ruff sin hallazgos; **123 pruebas, 86,33 %** de cobertura |
| `frontend` | Node 20, `npm ci`, Vitest + cobertura, build | **49 pruebas (14 archivos)**; cobertura de líneas **65,36 %**; build OK |
| `e2e` | Docker Compose, seed, espera de salud, Playwright (Chromium, Edge, Firefox y axe) | **14/14 pruebas** en 3 navegadores + axe |
| `docker` | Buildx + build de las imágenes backend y frontend (sin push) | backend **295 MB**, frontend **74,2 MB** |
| `sonar` | SonarQube 9.9, `scripts/sonar_local.py`, quality gate bloqueante | Gate **SaludFacil: OK** |
| `summary` | Resumen en el *step summary* y verificación del resultado de todos los jobs | Correcto |

El workflow comparte los reportes `coverage.xml` y `frontend/coverage/lcov.info`
con el job de SonarQube mediante artefactos, de modo que el análisis de calidad
usa exactamente la cobertura de la misma corrida.

## 3. SonarQube (RNF-08)

Servidor `sonarqube:9.9-community` en `http://localhost:9000` con el proyecto
`saludfacil`. El quality gate propio **SaludFacil** exige: mantenibilidad,
fiabilidad y seguridad **A**, cobertura **≥ 70 %**, duplicación **≤ 5 %**,
**0 bugs** y **0 vulnerabilidades**.

| Métrica | Valor |
|---------|-------|
| Mantenibilidad (rating) | **A** (1.0) |
| Fiabilidad (rating) | **A** (1.0) |
| Seguridad (rating) | **A** (1.0) |
| Cobertura | **72,2 %** |
| Duplicación | **0,0 %** |
| Bugs | **0** |
| Vulnerabilidades | **0** |
| Code smells | 8 |
| Líneas de código (ncloc) | 3 643 |
| Deuda técnica | 43 min |
| Complejidad ciclomática / cognitiva | 280 / 234 |
| **Quality gate** | **OK** |

Resultado crudo en `sonar-evidencia.json`; resumen legible en
`sonar-resumen.md`; salida del scanner en `sonar-scanner.log`.

## 4. Entrega continua (CD)

`.github/workflows/cd.yml` se dispara cuando el workflow **CI** termina con
éxito en `main` (evento `workflow_run`), o manualmente. Publica
`ghcr.io/<owner>/saludfacil-backend` y `...-frontend` con la etiqueta del commit
y `latest`. El job `deploy` solo se ejecuta si la variable
`DEPLOY_ENABLED=true` y las credenciales de destino existen; en ese caso hace
`docker compose -f docker-compose.prod.yml pull` y `up -d` por SSH.

> El repositorio del curso es privado y aún no tiene host de producción ni
> *secrets* cargados, por lo que **el despliegue automático no se ejecutó**. El
> procedimiento manual está en `docs/fase9/despliegue.md`.

## 5. Reproducción local

```powershell
# Pipeline básico (lint, unitarias, cobertura, build y builds Docker)
powershell -ExecutionPolicy Bypass -File scripts/ci-local.ps1

# Pipeline completo (agrega E2E y SonarQube); conserva el stack al terminar
powershell -ExecutionPolicy Bypass -File scripts/ci-local.ps1 -Full -KeepStack
```

SonarQube de forma aislada:

```powershell
docker compose -f docker-compose.sonar.yml up -d
python scripts/sonar_local.py
```

## 6. Evidencia (todo ejecutado)

| Archivo | Contenido |
|---------|-----------|
| `ci-local.log` / `ci-local-resumen.md` | Corrida del script local con Ruff, pytest, Vitest, build, Docker y E2E |
| `ruff.txt` | `ruff check backend tests --select E4,E7,E9,F` sin hallazgos |
| `pytest-coverage.txt` | 123 pruebas y 86,33 % de cobertura del backend |
| `vitest-coverage.txt` | 49 pruebas y cobertura del frontend |
| `frontend-build.txt` | Build de producción de Vite |
| `docker-build.txt` | Construcción de las imágenes backend y frontend |
| `e2e.txt` | Playwright: 14/14 en Chromium, Edge, Firefox y axe |
| `sonar-evidencia.json` / `sonar-resumen.md` / `sonar-scanner.log` | Análisis real y quality gate de SonarQube |
| `yaml-validation.txt` | Parseo de los 2 workflows y los 3 `docker-compose` |

## 7. Verificación remota en GitHub Actions

El pipeline se publicó en la rama `feature/hu-01-40` (PR #1) y se ejecutó de
verdad en GitHub Actions. La corrida final **46973804937** terminó con los
**6 jobs en éxito**: backend, frontend, E2E, Docker, SonarQube y resumen.

<https://github.com/Shadow1825/saludfacil/actions/runs/46973804937>

Las primeras corridas remotas detectaron tres problemas que no aparecían en el
entorno local y quedaron corregidos:

| Problema remoto | Causa | Corrección |
|-----------------|-------|------------|
| Backend: `ModuleNotFoundError: No module named 'tests'` | El workflow invocaba `pytest` como script (no añade la raíz a `sys.path` como `python -m pytest`) | `pytest.ini` con `pythonpath = backend .` y workflow con `python -m pytest` |
| E2E: `UniqueViolation` en `pg_type` al arrancar | Cuatro workers de uvicorn ejecutaban `create_all` a la vez sobre una BD vacía | *Advisory lock* de PostgreSQL en `backend/app/main.py` |
| SonarQube: `Errno 104` y luego 404 del proyecto | El servidor aún arrancaba y el proyecto no existía en una instancia nueva | Reintentos ante `ConnectionResetError` y `ensure_project()` idempotente |

## 8. Limitaciones y decisiones

- **Ejecución remota de GitHub Actions:** verificada (ver sección 7). El despliegue
  del CD sigue sin ejecutarse por falta de infraestructura de destino.
- **Despliegue automático:** requiere host, usuario, clave SSH y variables
  (`DEPLOY_ENABLED`, `DEPLOY_PATH`). Sin esa infraestructura el CD solo publica
  imágenes.
- **Credenciales de SonarQube:** `admin/admin` corresponden al servidor efímero
  local/CI (solo para análisis). Un servidor real debe cambiarlas y usar token;
  `scripts/sonar_local.py` acepta `SONAR_TOKEN`, `SONAR_LOGIN` y
  `SONAR_PASSWORD`.
- **SonarQube 9.9 LTS** usa base H2 embebida, suficiente para el análisis del
  proyecto; no debe usarse como servidor de producción.
- **Umbrales de cobertura:** backend 70 % (pytest-cov) y frontend 60 % líneas /
  55 % funciones / 70 % ramas / 60 % sentencias (Vitest). Son umbrales de
  regresión por debajo de la línea base medida (86,33 % y 65,36 %) para no
  romper el pipeline ante pequeños cambios.
- **Higiene de datos:** la primera corrida de E2E falló porque la base tenía 651
  citas de K6 que agotaban los horarios de 45 días. Se aplicó la limpieza
  documentada en `docs/requisitos.md` y la suite pasó 14/14. Este aprendizaje
  quedó incorporado como paso de seed y se recomienda limpiar datos de prueba
  antes de correr E2E.
