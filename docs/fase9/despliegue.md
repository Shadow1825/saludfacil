# Despliegue — SaludFacil (FASE 9)

El workflow `cd.yml` publica las imágenes en GitHub Container Registry (GHCR) y
puede actualizar un servidor por SSH. Esta guía describe ambas partes.

## 1. Imágenes publicadas

En cada corrida exitosa de CI sobre `main`:

```
ghcr.io/Shadow1825/saludfacil-backend:<sha-del-commit>
ghcr.io/Shadow1825/saludfacil-backend:latest
ghcr.io/Shadow1825/saludfacil-frontend:<sha-del-commit>
ghcr.io/Shadow1825/saludfacil-frontend:latest
```

## 2. Despliegue automático (opcional)

### Variables del repositorio (Settings → Secrets and variables → Actions → Variables)

| Variable | Ejemplo | Obligatoria |
|----------|---------|-------------|
| `DEPLOY_ENABLED` | `true` | Sí, para activar el job `deploy` |
| `DEPLOY_PATH` | `/opt/saludfacil` | Sí |
| `VITE_API_URL` | `/api` | No (por defecto `/api`) |

### Secretos del repositorio

| Secreto | Descripción | Obligatorio |
|---------|-------------|-------------|
| `DEPLOY_HOST` | IP o dominio del servidor | Sí |
| `DEPLOY_USER` | Usuario SSH | Sí |
| `DEPLOY_SSH_KEY` | Clave privada SSH | Sí |
| `DEPLOY_PORT` | Puerto SSH (por defecto 22) | No |
| `GHCR_TOKEN` | PAT con `read:packages` | No (usa `GITHUB_TOKEN`) |

El job `deploy` hace, en el servidor:

```bash
docker login ghcr.io
cd "$DEPLOY_PATH"
export BACKEND_IMAGE FRONTEND_IMAGE
docker compose -f docker-compose.prod.yml pull
docker compose -f docker-compose.prod.yml up -d --remove-orphans
docker image prune -f
```

## 3. Despliegue manual en el servidor

```bash
# 1. Obtener el compose y la plantilla de entorno
git clone https://github.com/Shadow1825/saludfacil.git
cd saludfacil
cp .env.prod.example .env
# editar .env: POSTGRES_PASSWORD, SECRET_KEY, CORS_ORIGINS, imágenes y puerto

# 2. Definir las imágenes a desplegar
export BACKEND_IMAGE=ghcr.io/Shadow1825/saludfacil-backend:latest
export FRONTEND_IMAGE=ghcr.io/Shadow1825/saludfacil-frontend:latest

# 3. Iniciar sesión y desplegar
echo "$GHCR_TOKEN" | docker login ghcr.io -u <usuario> --password-stdin
docker compose -f docker-compose.prod.yml pull
docker compose -f docker-compose.prod.yml up -d --remove-orphans
docker compose -f docker-compose.prod.yml ps
```

El stack de producción no expone PostgreSQL ni el backend: solo el frontend
(nginx) publica el puerto configurado en `FRONTEND_PORT` y hace de proxy de
`/api/` hacia el backend.

## 4. Verificación posterior

```bash
curl -fsS http://<host>:<FRONTEND_PORT>/api/health
# {"status":"ok","service":"saludfacil-api","database":"ok"}
```

## 5. Rollback

```bash
export BACKEND_IMAGE=ghcr.io/Shadow1825/saludfacil-backend:<sha-anterior>
export FRONTEND_IMAGE=ghcr.io/Shadow1825/saludfacil-frontend:<sha-anterior>
docker compose -f docker-compose.prod.yml up -d --remove-orphans
```
