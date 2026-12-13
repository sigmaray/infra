# Prometheus and Grafana

Prometheus receives OpenTelemetry metrics over OTLP/HTTP. Grafana is provisioned
with Prometheus as its default data source. Both services join the external Docker
network `infra`, so containers on that network can use `prometheus:9090`.

## Start

```sh
cp .env.example .env
# Edit .env and set a unique GRAFANA_ADMIN_PASSWORD.
docker compose up -d
```

Compose creates the bind-mount folders and a one-shot init service assigns them
to the Prometheus (UID `65534`) and Grafana (UID `472`) container users before
either service starts.

If Prometheus logs `permission denied` for `/prometheus/queries.active`, the
init service may not have completed successfully. Check it with:

```sh
docker compose ps -a volume-permissions
docker compose logs volume-permissions
```

The host interfaces are bound to loopback:

- Prometheus: <http://127.0.0.1:9090>
- Grafana: <http://127.0.0.1:3000>

OTLP/HTTP applications on `infra` should send metrics to:

```text
http://prometheus:9090/api/v1/otlp/v1/metrics
```

Configure the OTLP HTTP/protobuf protocol in each application. The Prometheus
receiver is intentionally available only to containers on the `infra` network;
it does not authenticate writes. To access the web interfaces remotely, use an
SSH tunnel or an authenticated reverse proxy.

PostgreSQL and Redis exporters start with their respective database stacks. The
Prometheus scrape jobs use `postgres-exporter:9187` and `redis-exporter:9121` on
the private `infra` network. To view them in Grafana Explore, query
`{job="postgres"}` or `{job="redis"}`.

## Node exporter (Linux host)

Node exporter is included in this Compose stack and Prometheus scrapes it
automatically. It reads host `/proc`, `/sys`, and root filesystem through
read-only mounts. Its HTTP port is not published on the host; it is reachable
from containers on `infra` only. In Grafana Explore, select Prometheus and query
`{job="node"}`. This setup targets a Linux Docker host; for Docker Desktop, use
a host-installed exporter or a VM-specific setup.
