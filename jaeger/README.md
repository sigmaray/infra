# Jaeger

[Jaeger](https://www.jaegertracing.io/) is a distributed tracing platform. This stack runs the official Jaeger v2 all-in-one image for local development and testing. It accepts OpenTelemetry Protocol (OTLP) traces over gRPC and HTTP and provides the Jaeger UI.

## Quick start

The external Docker network `infra` must exist. Create it once if needed:

```bash
docker network create infra
```

Start Jaeger:

```bash
cd jaeger
docker compose config --quiet
docker compose up -d
```

Open the UI at <http://127.0.0.1:16686/>. Check the stack with `docker compose ps` and stop it with `docker compose down`.

## Ports and exporters

| Purpose | Container port | Host default | Host endpoint | Endpoint for containers on `infra` |
|---------|----------------|--------------|---------------|-------------------------------------|
| Jaeger UI and query HTTP | 16686 | `JAEGER_UI_PORT=16686` | `http://127.0.0.1:16686` | `http://jaeger:16686` |
| OTLP gRPC | 4317 | `JAEGER_OTLP_GRPC_PORT=4317` | `http://127.0.0.1:4317` | `http://jaeger:4317` |
| OTLP HTTP | 4318 | `JAEGER_OTLP_HTTP_PORT=4318` | `http://127.0.0.1:4318` | `http://jaeger:4318` |

The host ports bind to `127.0.0.1` and can be changed through environment variables in the shell or a local `.env` file. No `.env` file is required for `docker compose config` or the default setup. For OTLP/HTTP, SDKs generally append `/v1/traces` to the endpoint (or accept a base endpoint and construct that path themselves); follow the SDK's exporter-specific configuration. For example, an OpenTelemetry Python SDK can use `OTEL_EXPORTER_OTLP_ENDPOINT=http://jaeger:4318` when running in a container on `infra`, or `http://127.0.0.1:4318` for a host process. SDK configuration differs by language and exporter.

Example Python setup (install the OpenTelemetry SDK and OTLP exporter packages in the application):

```python
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

provider = TracerProvider(resource=Resource.create({"service.name": "example-app"}))
provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint="http://jaeger:4318/v1/traces")))
trace.set_tracer_provider(provider)
```

## Data retention

The all-in-one configuration uses transient in-memory storage. Traces are lost when the container restarts or is removed; this stack does not provide durable retention or backups.

## Production security and suitability

This Compose configuration is **not production-ready**. Loopback host bindings limit direct host-published access, but containers attached to `infra` can reach Jaeger's UI and unauthenticated OTLP receivers. Jaeger all-in-one with in-memory storage is intended for development and testing; it is not a durable or horizontally scalable production storage design.

Before production use, design and validate a deployment for expected volume and retention, with supported persistent storage and backups, capacity planning, and an upgrade/rollback process. Restrict network paths to the receivers and UI. For any access outside a trusted private network, configure TLS and authentication (or place Jaeger behind a correctly configured TLS/authenticating reverse proxy or ingress); do not expose the UI or OTLP ports publicly without those controls. Store credentials and certificates as managed secrets, apply access controls, keep the image pinned and update it deliberately, and monitor Jaeger, its storage, and ingestion failures. Jaeger supports TLS and authentication configuration, but this Compose stack does not configure them, and loopback binding does not protect service-to-service traffic on `infra`.

See Jaeger's [security guidance](https://www.jaegertracing.io/docs/2.23/deployment/security/), [deployment documentation](https://www.jaegertracing.io/docs/2.23/deployment/), and [architecture guidance](https://www.jaegertracing.io/docs/2.23/architecture/) before designing a production deployment.
