#!/usr/bin/env python3
"""Analisis SonarQube reproducible para la FASE 9 (RNF-08).

El script solo usa la biblioteca estandar de Python para poder ejecutarse en
Windows, Linux y en GitHub Actions sin dependencias adicionales.

Flujo:
  1. Espera a que SonarQube responda ``UP``.
  2. Crea (o reutiliza) el quality gate ``SaludFacil`` con las condiciones del
     proyecto y lo asigna al proyecto.
  3. Ejecuta el scanner (local o via Docker) sobre el codigo y los reportes de
     cobertura generados por pytest-cov y Vitest.
  4. Espera el fin del procesamiento y consulta el quality gate.
  5. Guarda evidencia en ``docs/fase9/`` (JSON, Markdown y log del scanner).

Uso local (Windows/Linux con Docker):
    python scripts/sonar_local.py

Uso en CI (servidor ya levantado):
    python scripts/sonar_local.py --host-url http://localhost:9000 \
        --login admin --password admin
"""

from __future__ import annotations

import argparse
import base64
import http.client
import json
import os
import platform
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_EVIDENCE_DIR = ROOT / "docs" / "fase9"
SCANNER_IMAGE = "sonarsource/sonar-scanner-cli:latest"

# Condiciones del quality gate propio del proyecto (RNF-08).
# (metrica, operador, umbral)
GATE_CONDITIONS = [
    ("sqale_rating", "GT", "1"),  # mantenibilidad A
    ("reliability_rating", "GT", "1"),  # fiabilidad A
    ("security_rating", "GT", "1"),  # seguridad A
    ("coverage", "LT", "70"),  # cobertura >= 70 %
    ("duplicated_lines_density", "GT", "5"),  # duplicacion <= 5 %
    ("bugs", "GT", "0"),  # cero bugs
    ("vulnerabilities", "GT", "0"),  # cero vulnerabilidades
]
DESIRED_METRICS = {metric for metric, _op, _error in GATE_CONDITIONS}

MEASURE_LABELS = {
    "sqale_rating": "Mantenibilidad (rating)",
    "reliability_rating": "Fiabilidad (rating)",
    "security_rating": "Seguridad (rating)",
    "coverage": "Cobertura (%)",
    "duplicated_lines_density": "Duplicacion (%)",
    "bugs": "Bugs",
    "vulnerabilities": "Vulnerabilidades",
    "code_smells": "Code smells",
    "ncloc": "Lineas de codigo (ncloc)",
    "sqale_index": "Deuda tecnica (min)",
    "complexity": "Complejidad ciclomatica",
    "cognitive_complexity": "Complejidad cognitiva",
}
RATING = {"1.0": "A", "2.0": "B", "3.0": "C", "4.0": "D", "5.0": "E"}


def log(message: str) -> None:
    print(message, flush=True)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class SonarApi:
    """Cliente minimo de la Web API de SonarQube."""

    def __init__(self, host_url: str, login: str | None, password: str | None, token: str | None):
        self.host_url = host_url.rstrip("/")
        self.headers = {"Accept": "application/json"}
        if token:
            self.headers["Authorization"] = f"Bearer {token}"
        elif login:
            raw = f"{login}:{password or ''}".encode("utf-8")
            self.headers["Authorization"] = "Basic " + base64.b64encode(raw).decode("ascii")

    def request(
        self,
        method: str,
        path: str,
        params: dict[str, str] | None = None,
        timeout: int = 60,
    ) -> dict:
        url = f"{self.host_url}{path}"
        if params:
            url += "?" + urllib.parse.urlencode(params)
        request = urllib.request.Request(url, method=method, headers=self.headers)
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                body = response.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"SonarQube API {method} {path} -> HTTP {exc.code}: {body}") from exc
        except (urllib.error.URLError, OSError, http.client.HTTPException) as exc:
            # Incluye ConnectionResetError (Errno 104) y timeouts mientras el
            # servidor arranca: el llamador decide si reintenta.
            raise RuntimeError(f"No se pudo conectar con SonarQube en {self.host_url}: {exc}") from exc
        if not body:
            return {}
        try:
            return json.loads(body)
        except json.JSONDecodeError as exc:
            raise RuntimeError(f"Respuesta no JSON de {path}: {body[:300]}") from exc


def wait_for_server(api: SonarApi, timeout: int) -> None:
    deadline = time.monotonic() + timeout
    last_error = ""
    log(f"Esperando SonarQube en {api.host_url} ...")
    while time.monotonic() < deadline:
        try:
            status = api.request("GET", "/api/system/status", timeout=10).get("status")
            if status == "UP":
                log("SonarQube esta UP.")
                return
            last_error = f"estado={status}"
        except RuntimeError as exc:
            last_error = str(exc)
        time.sleep(5)
    raise RuntimeError(f"SonarQube no llego a UP en {timeout}s ({last_error})")


def ensure_project(api: SonarApi, project_key: str, project_name: str) -> None:
    """Crea el proyecto si no existe (servidor nuevo, como en CI)."""
    result = api.request("GET", "/api/projects/search", {"projects": project_key})
    if result.get("components"):
        return
    api.request("POST", "/api/projects/create", {"project": project_key, "name": project_name})
    log(f"Proyecto creado en SonarQube: {project_key} ({project_name}).")


def ensure_gate(api: SonarApi, gate_name: str, project_key: str) -> dict:
    gates = api.request("GET", "/api/qualitygates/list").get("qualitygates", [])
    gate = next((item for item in gates if item.get("name") == gate_name), None)
    if gate is None:
        created = api.request("POST", "/api/qualitygates/create", {"name": gate_name})
        gate_id = str(created.get("id", ""))
        if not gate_id:
            raise RuntimeError(f"No se pudo crear el gate {gate_name}: {created}")
        log(f"Quality gate creado: {gate_name} ({gate_id}).")
    else:
        gate_id = str(gate["id"])
        log(f"Quality gate existente: {gate_name} ({gate_id}).")

    current = api.request("GET", "/api/qualitygates/show", {"id": gate_id})
    conditions = current.get("conditions", [])
    current_metrics = {item.get("metric") for item in conditions}

    # Elimina condiciones heredadas que no forman parte del gate del proyecto.
    for item in conditions:
        if item.get("metric") not in DESIRED_METRICS:
            api.request("POST", "/api/qualitygates/delete_condition", {"id": str(item["id"])})
            log(f"Condicion heredada eliminada: {item.get('metric')}.")

    for metric, operator, error in GATE_CONDITIONS:
        if metric not in current_metrics:
            api.request(
                "POST",
                "/api/qualitygates/create_condition",
                {"gateId": gate_id, "metric": metric, "op": operator, "error": error},
            )
            log(f"Condicion agregada: {metric} {operator} {error}.")

    api.request("POST", "/api/qualitygates/select", {"projectKey": project_key, "gateId": gate_id})
    log(f"Quality gate {gate_name} asignado al proyecto {project_key}.")

    final = api.request("GET", "/api/qualitygates/show", {"id": gate_id})
    return {
        "id": gate_id,
        "name": final.get("name", gate_name),
        "conditions": [
            {
                "metric": item.get("metric"),
                "op": item.get("op"),
                "error": item.get("error"),
            }
            for item in final.get("conditions", [])
        ],
    }


def project_analysis_date(api: SonarApi, project_key: str) -> str | None:
    result = api.request("GET", "/api/projects/search", {"projects": project_key})
    components = result.get("components", [])
    if not components:
        return None
    component = components[0]
    # SonarQube 9.9 usa lastAnalysisDate; versiones anteriores usaban analysisDate.
    return component.get("lastAnalysisDate") or component.get("analysisDate")


def wait_for_analysis(api: SonarApi, project_key: str, previous: str | None, timeout: int) -> str | None:
    deadline = time.monotonic() + timeout
    log("Esperando el procesamiento del analisis ...")
    while time.monotonic() < deadline:
        current = project_analysis_date(api, project_key)
        if current and current != previous:
            log(f"Analisis procesado: {current}.")
            return current
        time.sleep(5)
    raise RuntimeError(f"SonarQube no proceso el analisis en {timeout}s.")


def scanner_command(api: SonarApi, args: argparse.Namespace) -> tuple[list[str], dict[str, str]]:
    auth: list[str] = []
    if args.token:
        auth.append(f"-Dsonar.token={args.token}")
    else:
        auth.append(f"-Dsonar.login={args.login}")
        auth.append(f"-Dsonar.password={args.password}")

    local_scanner = shutil.which("sonar-scanner")
    if local_scanner:
        command = [local_scanner, *auth, f"-Dsonar.projectKey={args.project_key}"]
        env = os.environ.copy()
        env["SONAR_HOST_URL"] = api.host_url
        return command, env

    if not shutil.which("docker"):
        raise RuntimeError(
            "No se encontro 'sonar-scanner' ni Docker. Instale Docker o el scanner de SonarQube."
        )

    # En Linux el contenedor comparte la red del host; en Windows/macOS Docker
    # Desktop expone host.docker.internal.
    docker_host_url = api.host_url
    network: list[str] = []
    if platform.system().lower() == "linux" and "localhost" in api.host_url:
        network = ["--network=host"]
        docker_host_url = api.host_url
    elif platform.system().lower() in {"windows", "darwin"} and "localhost" in api.host_url:
        docker_host_url = api.host_url.replace("localhost", "host.docker.internal")

    command = [
        "docker",
        "run",
        "--rm",
        *network,
        "-e",
        f"SONAR_HOST_URL={docker_host_url}",
        "-v",
        f"{ROOT}:/usr/src",
        "-w",
        "/usr/src",
        SCANNER_IMAGE,
        *auth,
        f"-Dsonar.projectKey={args.project_key}",
    ]
    return command, os.environ.copy()


def run_scanner(api: SonarApi, args: argparse.Namespace, log_path: Path) -> str | None:
    """Ejecuta el scanner y devuelve el id de la tarea de procesamiento (CE)."""
    command, env = scanner_command(api, args)
    log("Ejecutando scanner de SonarQube ...")
    log(" ".join(command))
    log_path.parent.mkdir(parents=True, exist_ok=True)
    task_id: str | None = None
    with log_path.open("w", encoding="utf-8") as log_file:
        process = subprocess.Popen(
            command,
            cwd=ROOT,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        assert process.stdout is not None
        for line in process.stdout:
            print(line, end="", flush=True)
            log_file.write(line)
            marker = "/api/ce/task?id="
            if marker in line:
                task_id = line.split(marker, 1)[1].strip().split()[0]
        return_code = process.wait()
    if return_code != 0:
        raise RuntimeError(f"El scanner termino con codigo {return_code}. Ver {log_path}.")
    return task_id


def wait_for_ce_task(api: SonarApi, task_id: str, timeout: int) -> dict:
    """Espera a que la tarea de procesamiento del scanner termine y la devuelve."""
    deadline = time.monotonic() + timeout
    log(f"Esperando la tarea de SonarQube {task_id} ...")
    while time.monotonic() < deadline:
        task = api.request("GET", "/api/ce/task", {"id": task_id}).get("task", {})
        status = task.get("status")
        if status == "SUCCESS":
            log("Tarea de analisis procesada correctamente.")
            return task
        if status in {"FAILED", "CANCELED"}:
            raise RuntimeError(f"La tarea {task_id} termino en estado {status}.")
        time.sleep(3)
    raise RuntimeError(f"La tarea {task_id} no termino en {timeout}s.")


def collect_measures(api: SonarApi, project_key: str) -> dict[str, str]:
    metrics = ",".join(MEASURE_LABELS)
    result = api.request(
        "GET",
        "/api/measures/component",
        {"component": project_key, "metricKeys": metrics},
    )
    measures = result.get("component", {}).get("measures", [])
    return {item["metric"]: item.get("value", "") for item in measures}


def collect_gate(api: SonarApi, project_key: str, timeout: int) -> dict:
    deadline = time.monotonic() + timeout
    last: dict = {}
    while time.monotonic() < deadline:
        last = api.request("GET", "/api/qualitygates/project_status", {"projectKey": project_key})
        status = last.get("projectStatus", {}).get("status")
        if status in {"OK", "ERROR"}:
            return last
        time.sleep(5)
    return last


def write_evidence(
    evidence_dir: Path,
    args: argparse.Namespace,
    gate: dict,
    gate_status: dict,
    measures: dict[str, str],
    analysis_date: str | None,
    started_at: str,
    finished_at: str,
) -> tuple[Path, Path, bool]:
    evidence_dir.mkdir(parents=True, exist_ok=True)
    project_status = gate_status.get("projectStatus", {})
    gate_ok = project_status.get("status") == "OK"

    payload = {
        "generated_at": utc_now(),
        "sonar_host_url": args.host_url,
        "project_key": args.project_key,
        "analysis_date": analysis_date,
        "scan_started_at": started_at,
        "scan_finished_at": finished_at,
        "quality_gate": {
            "id": gate["id"],
            "name": gate["name"],
            "status": project_status.get("status"),
            "ok": gate_ok,
            "conditions": project_status.get("conditions", []),
            "configured_conditions": gate["conditions"],
        },
        "measures": measures,
    }
    json_path = evidence_dir / "sonar-evidencia.json"
    json_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    def rating(value: str) -> str:
        return RATING.get(value, value)

    lines = [
        "# SonarQube — evidencia de la FASE 9 (RNF-08)",
        "",
        f"- **Servidor:** {args.host_url}",
        f"- **Proyecto:** `{args.project_key}`",
        f"- **Quality gate:** `{gate['name']}` — **{project_status.get('status', 'DESCONOCIDO')}**",
        f"- **Fecha del analisis:** {analysis_date or 'no disponible'}",
        f"- **Generado:** {utc_now()}",
        "",
        "## Metricas",
        "",
        "| Metrica | Valor |",
        "|---------|-------|",
    ]
    for metric, label in MEASURE_LABELS.items():
        value = measures.get(metric)
        if value is None:
            continue
        if metric.endswith("_rating"):
            value = f"{rating(value)} ({value})"
        elif metric == "sqale_index":
            value = f"{value} min"
        lines.append(f"| {label} | {value} |")

    lines += [
        "",
        "## Condiciones del quality gate",
        "",
        "| Metrica | Operador | Umbral | Valor | Estado |",
        "|---------|----------|--------|-------|--------|",
    ]
    for condition in project_status.get("conditions", []):
        lines.append(
            "| {metric} | {op} | {threshold} | {actual} | {status} |".format(
                metric=condition.get("metricKey", ""),
                op=condition.get("comparator", ""),
                threshold=condition.get("errorThreshold", ""),
                actual=condition.get("actualValue", ""),
                status=condition.get("status", ""),
            )
        )
    lines += [
        "",
        "## Resultado",
        "",
        "✅ El quality gate del proyecto se cumple." if gate_ok else "❌ El quality gate del proyecto NO se cumple.",
        "",
        "Evidencia cruda: `sonar-evidencia.json`. Log del scanner: `sonar-scanner.log`.",
        "",
    ]
    md_path = evidence_dir / "sonar-resumen.md"
    md_path.write_text("\n".join(lines), encoding="utf-8")
    return json_path, md_path, gate_ok


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Analisis SonarQube de SaludFacil (FASE 9).")
    parser.add_argument("--host-url", default=os.environ.get("SONAR_HOST_URL", "http://localhost:9000"))
    parser.add_argument("--login", default=os.environ.get("SONAR_LOGIN", "admin"))
    parser.add_argument("--password", default=os.environ.get("SONAR_PASSWORD", "admin"))
    parser.add_argument("--token", default=os.environ.get("SONAR_TOKEN"))
    parser.add_argument("--project-key", default=os.environ.get("SONAR_PROJECT_KEY", "saludfacil"))
    parser.add_argument("--project-name", default=os.environ.get("SONAR_PROJECT_NAME", "SaludFacil"))
    parser.add_argument("--gate-name", default=os.environ.get("SONAR_GATE_NAME", "SaludFacil"))
    parser.add_argument("--timeout", type=int, default=600, help="Segundos de espera del servidor/analisis.")
    parser.add_argument("--gate-timeout", type=int, default=300, help="Segundos de espera del quality gate.")
    parser.add_argument("--skip-scan", action="store_true", help="Solo consulta la ultima evidencia.")
    parser.add_argument("--skip-gate", action="store_true", help="No crea ni asigna el quality gate.")
    parser.add_argument("--no-gate-wait", action="store_true", help="No espera el resultado del quality gate.")
    parser.add_argument("--evidence-dir", type=Path, default=DEFAULT_EVIDENCE_DIR)
    return parser.parse_args()


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    args = parse_args()
    api = SonarApi(args.host_url, args.login, args.password, args.token)
    started_at = utc_now()
    try:
        wait_for_server(api, args.timeout)
        ensure_project(api, args.project_key, args.project_name)
        gate = (
            {"id": "", "name": args.gate_name, "conditions": []}
            if args.skip_gate
            else ensure_gate(api, args.gate_name, args.project_key)
        )

        previous = project_analysis_date(api, args.project_key)
        if not args.skip_scan:
            task_id = run_scanner(api, args, args.evidence_dir / "sonar-scanner.log")
            if task_id:
                task = wait_for_ce_task(api, task_id, args.timeout)
                analysis_date = task.get("executedAt") or project_analysis_date(api, args.project_key)
            else:
                analysis_date = wait_for_analysis(api, args.project_key, previous, args.timeout)
        else:
            analysis_date = previous

        gate_status = (
            {"projectStatus": {"status": "DESCONOCIDO", "conditions": []}}
            if args.no_gate_wait
            else collect_gate(api, args.project_key, args.gate_timeout)
        )
        measures = collect_measures(api, args.project_key)
        finished_at = utc_now()
        json_path, md_path, gate_ok = write_evidence(
            args.evidence_dir,
            args,
            gate,
            gate_status,
            measures,
            analysis_date,
            started_at,
            finished_at,
        )

        log("")
        log(f"Quality gate: {gate_status.get('projectStatus', {}).get('status')}")
        log(f"Cobertura: {measures.get('coverage', 'n/d')} %")
        log(f"Bugs: {measures.get('bugs', 'n/d')} | Vulnerabilidades: {measures.get('vulnerabilities', 'n/d')}")
        log(f"Evidencia: {json_path}")
        log(f"Resumen:   {md_path}")
        if not args.no_gate_wait and not gate_ok:
            log("ERROR: el quality gate no se cumple.")
            return 1
        return 0
    except Exception as exc:  # noqa: BLE001 - el script de CI debe reportar el error completo
        log(f"ERROR: {exc}")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
