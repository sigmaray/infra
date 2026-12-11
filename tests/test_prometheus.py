from __future__ import annotations

import json
import os
import tempfile
import time
from pathlib import Path

import pytest
import requests

from helpers import REPO_ROOT, docker_compose, ensure_infra_network, run

pytestmark = [pytest.mark.prometheus]


def test_docker_compose_config(docker, ci_env) -> None:
    docker_compose(
        "config",
        "--quiet",
        cwd=REPO_ROOT / "prometheus",
        env=ci_env,
    )


@pytest.mark.integration
def test_prometheus_otlp_and_grafana(docker, ci_env) -> None:
    prometheus_dir = REPO_ROOT / "prometheus"
    prometheus_url = f"http://127.0.0.1:{ci_env['PROMETHEUS_PORT']}"
    grafana_url = f"http://127.0.0.1:{ci_env['GRAFANA_PORT']}"
    auth = (ci_env["GRAFANA_ADMIN_USER"], ci_env["GRAFANA_ADMIN_PASSWORD"])

    with tempfile.TemporaryDirectory(prefix="infra-prometheus-") as temp_dir:
        data_root = Path(temp_dir)
        prometheus_data = data_root / "prometheus"
        grafana_data = data_root / "grafana"
        prometheus_data.mkdir()
        grafana_data.mkdir()

        # Match the UIDs used by the official container images on bind mounts.
        for path, uid, gid in ((prometheus_data, 65534, 65534), (grafana_data, 472, 0)):
            run(
                "docker",
                "run",
                "--rm",
                "-v",
                f"{path}:/data",
                "alpine:3.21",
                "chown",
                f"{uid}:{gid}",
                "/data",
            )

        compose_env = {
            **ci_env,
            "PROMETHEUS_DATA_DIR": str(prometheus_data),
            "GRAFANA_DATA_DIR": str(grafana_data),
        }
        try:
            ensure_infra_network()
            docker_compose("up", "-d", cwd=prometheus_dir, env=compose_env)

            deadline = time.monotonic() + 120
            while True:
                try:
                    health = requests.get(f"{grafana_url}/api/health", timeout=3)
                    health.raise_for_status()
                    assert health.json().get("database") == "ok"
                    break
                except (requests.RequestException, AssertionError):
                    if time.monotonic() >= deadline:
                        raise
                    time.sleep(2)

            metrics_payload = {
                "resourceMetrics": [
                    {
                        "resource": {
                            "attributes": [
                                {
                                    "key": "service.name",
                                    "value": {"stringValue": "infra-prometheus-test"},
                                }
                            ]
                        },
                        "scopeMetrics": [
                            {
                                "metrics": [
                                    {
                                        "name": "infra_test_gauge",
                                        "gauge": {
                                            "dataPoints": [
                                                {
                                                    "timeUnixNano": str(time.time_ns()),
                                                    "asInt": "42",
                                                }
                                            ]
                                        },
                                    }
                                ]
                            }
                        ],
                    }
                ]
            }
            exporter = run(
                "docker",
                "run",
                "--rm",
                "--network",
                "infra",
                "curlimages/curl:8.12.1",
                "-fsS",
                "-H",
                "Content-Type: application/json",
                "-d",
                json.dumps(metrics_payload),
                "http://prometheus:9090/api/v1/otlp/v1/metrics",
            )
            assert exporter.returncode == 0

            deadline = time.monotonic() + 30
            while True:
                query = requests.get(
                    f"{prometheus_url}/api/v1/query",
                    params={
                        "query": 'infra_test_gauge{job="infra-prometheus-test"}'
                    },
                    timeout=5,
                )
                query.raise_for_status()
                results = query.json()["data"]["result"]
                if results and float(results[0]["value"][1]) == 42:
                    break
                if time.monotonic() >= deadline:
                    pytest.fail("Prometheus did not ingest the OTLP test metric")
                time.sleep(1)

            datasources = requests.get(
                f"{grafana_url}/api/datasources",
                auth=auth,
                timeout=5,
            )
            datasources.raise_for_status()
            assert any(item["uid"] == "prometheus" for item in datasources.json())
        finally:
            docker_compose("down", cwd=prometheus_dir, env=compose_env, check=False)
            run(
                "docker",
                "run",
                "--rm",
                "-v",
                f"{data_root}:/data",
                "alpine:3.21",
                "chown",
                "-R",
                f"{os.getuid()}:{os.getgid()}",
                "/data",
                check=False,
            )
