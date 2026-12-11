from __future__ import annotations

import time

import pytest
import requests

from helpers import REPO_ROOT, docker_compose, ensure_infra_network, run

pytestmark = [pytest.mark.jaeger]


def test_docker_compose_config(docker) -> None:
    docker_compose("config", "--quiet", cwd=REPO_ROOT / "jaeger")


@pytest.mark.integration
def test_jaeger_ui_and_otlp(docker, ci_env) -> None:
    jaeger_dir = REPO_ROOT / "jaeger"
    base_url = f"http://127.0.0.1:{ci_env['JAEGER_UI_PORT']}"

    try:
        ensure_infra_network()
        docker_compose("up", "-d", cwd=jaeger_dir)

        deadline = time.monotonic() + 120
        while True:
            try:
                response = requests.get(f"{base_url}/", timeout=3)
                response.raise_for_status()
                assert "Jaeger" in response.text
                break
            except (requests.RequestException, AssertionError):
                if time.monotonic() >= deadline:
                    raise
                time.sleep(2)

        # Send one OTLP/HTTP JSON span from a peer on infra, then confirm Jaeger indexed its service.
        payload = (
            '{"resourceSpans":[{"resource":{"attributes":[{"key":"service.name",'
            '"value":{"stringValue":"jaeger-test"}}]},"scopeSpans":[{"spans":['
            '{"traceId":"0123456789abcdef0123456789abcdef",'
            '"spanId":"0123456789abcdef","name":"integration-test",'
            '"kind":1,"startTimeUnixNano":"1700000000000000000",'
            '"endTimeUnixNano":"1700000001000000000"}]}]}]}'
        )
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
            payload,
            "http://jaeger:4318/v1/traces",
        )
        assert exporter.returncode == 0

        deadline = time.monotonic() + 30
        while True:
            services = requests.get(f"{base_url}/api/v3/services", timeout=5)
            services.raise_for_status()
            if "jaeger-test" in services.json().get("services", []):
                break
            if time.monotonic() >= deadline:
                pytest.fail("Jaeger did not index the OTLP test span")
            time.sleep(1)
    finally:
        docker_compose("down", cwd=jaeger_dir, check=False)
