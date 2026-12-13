from __future__ import annotations

import time

import pytest
import requests

from helpers import REPO_ROOT, docker_compose, ensure_infra_network, run

pytestmark = [pytest.mark.jaeger]


def test_docker_compose_config(docker) -> None:
    docker_compose(
        "config",
        "--quiet",
        cwd=REPO_ROOT / "jaeger",
        env={"JAEGER_UI_USER": "admin", "JAEGER_UI_PASSWORD_HASH": "test-hash"},
    )


@pytest.mark.integration
def test_jaeger_ui_and_otlp(docker, ci_env) -> None:
    jaeger_dir = REPO_ROOT / "jaeger"
    base_url = f"http://127.0.0.1:{ci_env['JAEGER_UI_PORT']}"
    auth = (ci_env["JAEGER_UI_USER"], ci_env["JAEGER_UI_PASSWORD"])

    try:
        ensure_infra_network()
        password_hash = run(
            "docker",
            "run",
            "--rm",
            "caddy:2.10.0-alpine",
            "caddy",
            "hash-password",
            "--plaintext",
            ci_env["JAEGER_UI_PASSWORD"],
        ).stdout.strip()
        auth_env = {
            "JAEGER_UI_USER": ci_env["JAEGER_UI_USER"],
            "JAEGER_UI_PASSWORD_HASH": password_hash,
            "JAEGER_UI_PORT": ci_env["JAEGER_UI_PORT"],
            "JAEGER_OTLP_GRPC_PORT": ci_env["JAEGER_OTLP_GRPC_PORT"],
            "JAEGER_OTLP_HTTP_PORT": ci_env["JAEGER_OTLP_HTTP_PORT"],
            "JAEGER_UPSTREAM": "jaeger-test",
            "JAEGER_NETWORK_ALIAS": "jaeger-test",
        }
        docker_compose("-p", "infra-test-jaeger", "up", "-d", cwd=jaeger_dir, env=auth_env)

        # A previous Compose stack may share the infra network; target this
        # test's Jaeger directly through its isolated host port.
        deadline = time.monotonic() + 120
        while True:
            try:
                unauthorized = requests.get(f"{base_url}/", timeout=3)
                break
            except requests.RequestException:
                if time.monotonic() >= deadline:
                    raise
                time.sleep(1)
        assert unauthorized.status_code == 401

        deadline = time.monotonic() + 120
        while True:
            try:
                response = requests.get(f"{base_url}/", auth=auth, timeout=3)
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
        exporter = requests.post(
            f"http://127.0.0.1:{ci_env['JAEGER_OTLP_HTTP_PORT']}/v1/traces",
            headers={"Content-Type": "application/json"},
            data=payload,
            timeout=10,
        )
        exporter.raise_for_status()

        deadline = time.monotonic() + 30
        while True:
            services = requests.get(f"{base_url}/api/v3/services", auth=auth, timeout=5)
            services.raise_for_status()
            if "jaeger-test" in services.json().get("services", []):
                break
            if time.monotonic() >= deadline:
                pytest.fail("Jaeger did not index the OTLP test span")
            time.sleep(1)
    finally:
        docker_compose(
            "-p",
            "infra-test-jaeger",
            "down",
            cwd=jaeger_dir,
            env=auth_env if "auth_env" in locals() else None,
            check=False,
        )
