# Caddy reverse proxy

[Caddy](https://caddyserver.com/) reverse proxy for HTTP services on the shared `infra` Docker network.

| Component | Container | Host ports | Backend |
|-----------|-----------|------------|---------|
| Caddy (HTTP + HTTPS) | `reverse-proxy` | `80`, `443` | `wg-easy:51821`, `static-web:80`, `freshrss:80`, `uptime-kuma:3001`, `beszel:8090`, `portainer:9000`, `bugsink:8000`, `glitchtip:8000`, `jaeger-ui-auth:80` by hostname |

**Not proxied** (by design):

- **postgres** — database protocol; stays on `127.0.0.1` only inside the postgres stack
- **redis** — cache protocol; stays on `127.0.0.1` only inside the redis stack
- **3proxy** — HTTP CONNECT and SOCKS5 are not HTTP routes; expose them from [`../3proxy`](../3proxy) directly.

## Quick start

Prerequisites: the `infra` network must exist (`docker network create infra` on first deploy).

```bash
cd reverse-proxy
cp .env.example .env
cp Caddyfile.example Caddyfile
# edit .env and Caddyfile for production
docker compose up -d
```

For Jaeger, configure credentials in [`../jaeger/.env.example`](../jaeger/.env.example), start that stack first, and set `JAEGER_HOST` in this `.env` to the production hostname. The Caddy route uses HTTPS for the primary hostname and forwards through the Jaeger authentication proxy.

Configure wg-easy for access via Caddy:

```bash
cd ../wg-easy
# in .env:
#   INIT_HOST=<public IP or domain>
#   INSECURE=true
#   WG_EASY_WEB_BIND_ADDRESS=127.0.0.1
docker compose up -d
```

Verify:

```bash
docker compose ps
docker compose logs -f caddy

# local (Host header required when not using *.localhost DNS)
curl -fsS -H 'Host: wg.infra.local' http://127.0.0.1/

# local (*.localhost — internal CA; use -k with curl)
curl -fsSk https://wg.localhost/
curl -fsSk -u jaeger https://jaeger.localhost/
curl -fsSk https://static.localhost/
curl -fsSk https://freshrss.localhost/
curl -fsSk https://status.localhost/
curl -fsSk https://beszel.localhost/
curl -fsSk https://portainer.localhost/api/status
curl -fsSk https://bugsink.localhost/health/ready
curl -fsSk https://glitchtip.localhost/
```

## Environment variables

| Variable | Default | Description |
|----------|---------|-------------|
| `WG_EASY_HOST` | `wg.localhost` | Primary hostname for wg-easy web UI |
| `WG_EASY_ALT_HOST` | `wg.infra.local` | Alternate hostname (useful with `Host:` header) |
| `WG_EASY_WEB_PORT` | `51821` | wg-easy container port on `infra` network |
| `STATIC_WEB_HOST` | `static.localhost` | Primary hostname for static file web server |
| `STATIC_WEB_ALT_HOST` | `static.infra.local` | Alternate hostname for static web |
| `FRESHRSS_HOST` | `freshrss.localhost` | Primary hostname for FreshRSS |
| `FRESHRSS_ALT_HOST` | `freshrss.infra.local` | Alternate hostname for FreshRSS |
| `UPTIME_KUMA_HOST` | `status.localhost` | Primary hostname for Uptime Kuma |
| `UPTIME_KUMA_ALT_HOST` | `status.infra.local` | Alternate hostname for Uptime Kuma |
| `BESZEL_HOST` | `beszel.localhost` | Primary hostname for Beszel |
| `BESZEL_ALT_HOST` | `beszel.infra.local` | Alternate hostname for Beszel |
| `PORTAINER_HOST` | `portainer.localhost` | Primary hostname for Portainer |
| `PORTAINER_ALT_HOST` | `portainer.infra.local` | Alternate hostname for Portainer |
| `BUGSINK_HOST` | `bugsink.localhost` | Primary hostname for Bugsink |
| `BUGSINK_ALT_HOST` | `bugsink.infra.local` | Alternate hostname for Bugsink |
| `GLITCHTIP_HOST` | `glitchtip.localhost` | Primary hostname for GlitchTip |
| `GLITCHTIP_ALT_HOST` | `glitchtip.infra.local` | Alternate hostname for GlitchTip |
| `JAEGER_HOST` | `jaeger.localhost` | HTTPS hostname for the authenticated Jaeger UI |
| `CADDY_HTTP_PORT` | `80` | Host port for Caddy HTTP |
| `CADDY_HTTPS_PORT` | `443` | Host port for Caddy HTTPS |
| `CADDY_ACME_EMAIL` | _(empty)_ | Contact email for Let's Encrypt (recommended in production) |
| `CADDY_BIND_ADDRESS` | `0.0.0.0` | Bind for Caddy (`127.0.0.1` for local only) |

Caddy reads hostnames from `.env` via `env_file` and substitutes variables in `Caddyfile`. Copy `Caddyfile.example` to `Caddyfile` and edit it for your domains and services.

Primary hostnames (`WG_EASY_HOST`, etc.) get automatic HTTPS: Let's Encrypt for public domains, Caddy's internal CA for `*.localhost`. Alternate hostnames (`*_ALT_HOST`, default `*.infra.local`) stay HTTP-only so `curl -H 'Host: …' http://127.0.0.1/` keeps working without TLS.

For Let's Encrypt expiry notifications, uncomment the global `email` block at the top of `Caddyfile` and set `CADDY_ACME_EMAIL` in `.env`.

## Layout

```
reverse-proxy/
├── docker-compose.yml
├── Caddyfile.example
├── Caddyfile                    # copy from example, gitignored
├── .env.example
├── .env                         # gitignored
├── data/                        # TLS certificates (gitignored)
└── config/                      # Caddy autosave config (gitignored)
```

## Access patterns

### wg-easy web UI

1. **Via Caddy (recommended):** set `WG_EASY_HOST=wg.example.com`, point DNS to the server, open TCP `80` and `443`. Keep `WG_EASY_WEB_BIND_ADDRESS=127.0.0.1` in wg-easy and set `INSECURE=false`.
2. **Direct:** set `WG_EASY_WEB_BIND_ADDRESS=0.0.0.0` and open TCP `51821` in the firewall.
3. **SSH tunnel:** keep default `127.0.0.1` bind and use `ssh -L`.

### static-web

1. **Via Caddy (recommended):** set `STATIC_WEB_HOST=static.example.com`, point DNS to the server. Keep `STATIC_WEB_BIND_ADDRESS=127.0.0.1` in static-web.
2. **Direct:** set `STATIC_WEB_BIND_ADDRESS=0.0.0.0` and open TCP `8080` in the firewall.

### freshrss

1. **Via Caddy (recommended):** set `FRESHRSS_HOST=freshrss.example.com`, point DNS to the server. Keep `FRESHRSS_BIND_ADDRESS=127.0.0.1` in freshrss.
2. **Direct:** set `FRESHRSS_BIND_ADDRESS=0.0.0.0` and open TCP `8081` in the firewall.

### uptime-kuma

1. **Via Caddy (recommended):** set `UPTIME_KUMA_HOST=status.example.com`, point DNS to the server. Keep `UPTIME_KUMA_BIND_ADDRESS=127.0.0.1` in uptime-kuma.
2. **Direct:** set `UPTIME_KUMA_BIND_ADDRESS=0.0.0.0` and open TCP `8083` in the firewall.

### beszel

1. **Via Caddy (recommended):** set `BESZEL_HOST=beszel.example.com`, point DNS to the server. Keep `BESZEL_BIND_ADDRESS=127.0.0.1` in beszel and set `BESZEL_APP_URL=https://beszel.example.com`.
2. **Direct:** set `BESZEL_BIND_ADDRESS=0.0.0.0` and open TCP `8090` in the firewall.

### portainer

1. **Via Caddy (recommended):** set `PORTAINER_HOST=portainer.example.com`, point DNS to the server. Keep `PORTAINER_BIND_ADDRESS=127.0.0.1` in portainer.
2. **Direct:** set `PORTAINER_BIND_ADDRESS=0.0.0.0` and open TCP `9443` in the firewall. Use HTTPS (self-signed by default).

### bugsink

1. **Via Caddy (recommended):** set `BUGSINK_HOST=bugsink.example.com`, point DNS to the server. Keep `BUGSINK_BIND_ADDRESS=127.0.0.1` in bugsink and set the public URL in the Bugsink web UI.
2. **Direct:** set `BUGSINK_BIND_ADDRESS=0.0.0.0` and open TCP `8000` in the firewall.

### glitchtip

1. **Via Caddy (recommended):** set `GLITCHTIP_HOST=glitchtip.example.com`, point DNS to the server, and keep GlitchTip's host port on `127.0.0.1`.
2. **Direct:** GlitchTip's default Compose configuration intentionally has no public bind option. Use an SSH tunnel to `127.0.0.1:8001` for temporary host access.
3. Configure `GLITCHTIP_DOMAIN`, allowed hosts, and CSRF trusted origins in [`../glitchtip/.env.example`](../glitchtip/.env.example) to match the public HTTPS hostname.

### 3proxy (HTTP + SOCKS5)

Manage proxy access in [`../3proxy`](../3proxy). Docker apps can join `3proxy_default` to connect directly to `3proxy:3128` / `3proxy:1080`; host and remote clients use the ports published by the 3proxy stack.

## Operations

```bash
# logs
docker compose logs -f caddy

# validate Caddyfile
docker run --rm -v "$(pwd)/Caddyfile:/etc/caddy/Caddyfile:ro" \
  --env-file .env caddy:2.10.0-alpine caddy validate --config /etc/caddy/Caddyfile

# restart after .env or Caddyfile changes
docker compose up -d

# stop
docker compose down
```

## VPS deployment

1. Copy `reverse-proxy/` to the server (e.g. `~/r/d/reverse-proxy`).
2. Ensure `infra` network exists (`postgres/` or `3proxy/` running, or `docker network create infra`).
3. Create `.env` with production hostnames (`WG_EASY_HOST=wg.example.com`).
4. Copy and edit `Caddyfile` (`cp Caddyfile.example Caddyfile`).
5. Open TCP `80` and `443` in the firewall.
6. Point `WG_EASY_HOST` DNS at the server.
7. Set `CADDY_ACME_EMAIL` in `.env` (recommended).
8. Run `docker compose up -d`.

Recommended startup order:

```bash
# 1. Shared infrastructure (creates infra network)
cd ~/r/d/postgresql && docker compose up -d
cd ~/r/d/3proxy && ./scripts/generate-3proxy-cfg.sh && docker compose up -d

# 2. VPN with web UI on infra network
cd ~/r/d/wg-easy && docker compose up -d

# 2b. Static file web server
cd ~/r/d/static-web && cp public/index.html.example public/index.html && docker compose up -d

# 3. Reverse proxy (Caddy)
cd ~/r/d/reverse-proxy && cp Caddyfile.example Caddyfile && docker compose up -d
```

## Security notes

- Keep wg-easy web UI on `127.0.0.1` when using Caddy — only reverse-proxy should be internet-facing on ports `80` and `443`.
- Restrict proxy ports (`3128`, `1080`) in the 3proxy stack/firewall; require strong `PROXY_PASSWORD`.
- postgres is not exposed through this stack.
- portainer has full Docker socket access — restrict UI access and prefer Caddy with authentication upstream when possible.
- Caddy persists TLS certificates in `data/`; do not delete it in production unless you intend to re-issue certs.
