# GlitchTip

[GlitchTip](https://glitchtip.com/) is a self-hosted, Sentry-compatible error tracker. This stack uses the shared `infra` Docker network, PostgreSQL, and Redis. The GlitchTip host port is bound to loopback; production traffic should go through Caddy over HTTPS.

| Access | URL |
|--------|-----|
| Via Caddy | `https://<GLITCHTIP_HOST>/` |
| Direct (host) | `http://127.0.0.1:8001/` |
| Docker apps | `http://glitchtip:8000/` |
| Sentry DSN | Copy from a project's settings after setup |

## Production setup

GlitchTip 7 requires PostgreSQL 15 or newer. The shared PostgreSQL service in this repository uses PostgreSQL 16. Make a database backup before upgrading a production PostgreSQL instance or GlitchTip version.

Create a dedicated database owner and database on the shared PostgreSQL server. Connect as the PostgreSQL administrator, then run:

```sql
CREATE ROLE glitchtip LOGIN;
\password glitchtip
CREATE DATABASE glitchtip OWNER glitchtip;
```

Enter a strong, unique password at the `\\password` prompt. It will not be written to shell history. Use the same password in `GLITCHTIP_DATABASE_URL`, URL-encoding reserved characters.

Prepare the application:

```bash
cd glitchtip
cp .env.example .env
```

Edit `.env` before starting:

- Generate `GLITCHTIP_SECRET_KEY` with `openssl rand -base64 50`.
- Set `GLITCHTIP_DATABASE_URL` to the dedicated role's connection string.
- Set `GLITCHTIP_REDIS_PASSWORD` to the same value as `REDIS_PASSWORD` in `../redis/.env`.
- Set `GLITCHTIP_DOMAIN` to the canonical public URL, including `https://`.
- Set `GLITCHTIP_ALLOWED_HOSTS` to the exact public and local Caddy hostnames you use.
- Set `GLITCHTIP_CSRF_TRUSTED_ORIGINS` to those origins, including their schemes.
- Configure `GLITCHTIP_EMAIL_URL` with the production SMTP server and a valid sender address.

The example restricts account registration and organization creation. Create the first admin directly in the container after starting GlitchTip:

```bash
docker compose up -d
docker compose exec glitchtip ./manage.py createsuperuser
```

Then sign in via the public HTTPS URL, create an organization and project, and configure SDKs with the generated DSN. User and organization creation remain disabled by default; create additional users through the administrative workflow.

## Verify and operate

```bash
docker compose ps
curl -fsS http://127.0.0.1:8001/
docker compose logs -f glitchtip
```

GlitchTip 7 runs web requests and background tasks in one service. Do not add a separate worker based on older GlitchTip Compose examples. Database migrations run at startup; back up PostgreSQL before upgrades, then update the pinned image tag deliberately and run `docker compose pull && docker compose up -d`.

## Reverse proxy

Keep the published host port on `127.0.0.1`. In `../reverse-proxy/.env`, set `GLITCHTIP_HOST` to the public hostname. Copy the updated `Caddyfile.example` if you already have a Caddyfile, review it, then reload with `docker compose up -d` from `reverse-proxy/`. Point DNS to the server and allow inbound TCP 80/443. Caddy supplies HTTPS and forwards requests to `glitchtip:8000` over the private Docker network.

## Data and backups

PostgreSQL holds events, users, and configuration. Back it up alongside the other application databases using `../postgres-backup/` or a regular `pg_dump`. The named `uploads` volume stores uploaded sourcemaps and debug files; back it up separately if you use those features. Redis is used for queue, cache, and sessions and is not the authoritative event store.

```bash
docker compose exec -T glitchtip ./manage.py check
docker compose down
```

`docker compose down` preserves the named upload volume. Avoid `docker compose down -v` unless you intend to delete uploaded files.

## Production security choices

- The web port binds only to loopback, and the service joins only the existing `infra` network.
- The image is pinned to `7.0.1`; upgrades are deliberate.
- Database access uses a dedicated PostgreSQL role rather than the cluster administrator.
- Registration and organization creation are disabled; uptime checks cannot target private addresses (SSRF protection).
- Host headers and CSRF trusted origins are explicit, not wildcarded.
- Secret values belong in the untracked `.env`, never in Git.
- Keep PostgreSQL, Redis, and the upload volume backed up and protect those backups.
