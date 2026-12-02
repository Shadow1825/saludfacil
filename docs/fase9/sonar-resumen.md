# SonarQube — evidencia de la FASE 9 (RNF-08)

- **Servidor:** http://localhost:9000
- **Proyecto:** `saludfacil`
- **Quality gate:** `SaludFacil` — **OK**
- **Fecha del analisis:** 2026-11-13T04:48:56+0000
- **Generado:** 2026-11-13T04:48:58+00:00

## Metricas

| Metrica | Valor |
|---------|-------|
| Mantenibilidad (rating) | A (1.0) |
| Fiabilidad (rating) | A (1.0) |
| Seguridad (rating) | A (1.0) |
| Cobertura (%) | 72.2 |
| Duplicacion (%) | 0.0 |
| Bugs | 0 |
| Vulnerabilidades | 0 |
| Code smells | 8 |
| Lineas de codigo (ncloc) | 3643 |
| Deuda tecnica (min) | 43 min |
| Complejidad ciclomatica | 280 |
| Complejidad cognitiva | 234 |

## Condiciones del quality gate

| Metrica | Operador | Umbral | Valor | Estado |
|---------|----------|--------|-------|--------|
| reliability_rating | GT | 1 | 1 | OK |
| security_rating | GT | 1 | 1 | OK |
| sqale_rating | GT | 1 | 1 | OK |
| coverage | LT | 70 | 72.2 | OK |
| duplicated_lines_density | GT | 5 | 0.0 | OK |
| bugs | GT | 0 | 0 | OK |
| vulnerabilities | GT | 0 | 0 | OK |

## Resultado

✅ El quality gate del proyecto se cumple.

Evidencia cruda: `sonar-evidencia.json`. Log del scanner: `sonar-scanner.log`.
