# Prometheus and Grafana

Prometheus receives OpenTelemetry metrics over OTLP/HTTP. Grafana is provisioned
with Prometheus as its default data source. Both services join the external Docker
network `infra`, so containers on that network can use `prometheus:9090`.

## Start

```sh
cp .env.example .env
# Edit .env and set a unique GRAFANA_ADMIN_PASSWORD.
mkdir -p prometheus_data grafana_data
sudo chown 65534:65534 prometheus_data
sudo chown 472:0 grafana_data
docker compose up -d
```

Prometheus writes as UID `65534`; Grafana writes as UID `472`. The ownership
commands above let both containers persist data in these bind-mounted folders.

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
