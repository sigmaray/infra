from __future__ import annotations

import json
import socket
import time
import uuid

import pytest
import requests

from helpers import REPO_ROOT, docker_compose, run

pytestmark = [pytest.mark.glitchtip]


def test_docker_compose_config_and_production_bind(docker, ci_env) -> None:
    glitchtip_dir = REPO_ROOT / "glitchtip"
    result = docker_compose(
        "config",
        "--format",
        "json",
        cwd=glitchtip_dir,
        env=ci_env,
    )
    config = json.loads(result.stdout)
    service = config["services"]["glitchtip"]

    assert service["image"] == "glitchtip/glitchtip:7.0.1"
    assert service["ports"] == [
        {
            "mode": "ingress",
            "host_ip": "127.0.0.1",
            "published": "18001",
            "target": 8000,
            "protocol": "tcp",
        }
    ]
    assert service["environment"]["ENABLE_USER_REGISTRATION"] == "False"
    assert service["environment"]["ENABLE_ORGANIZATION_CREATION"] == "False"
    assert service["environment"]["GLITCHTIP_UPTIME_ALLOW_PRIVATE_IPS"] == "False"
    assert service["environment"]["VALKEY_DATABASE"] == "3"
    assert service["environment"]["ALLOWED_HOSTS"].endswith(",localhost,127.0.0.1")


@pytest.mark.integration
def test_glitchtip_local_and_docker_network(docker, ci_env, tmp_path) -> None:
    glitchtip_dir = REPO_ROOT / "glitchtip"
    project = f"glitchtip-ci-{uuid.uuid4().hex[:8]}"
    postgres_name = f"{project}-postgres"
    redis_name = f"{project}-redis"
    network_alias = f"{project}-web"
    password = ci_env["POSTGRES_PASSWORD"]
    redis_password = ci_env["REDIS_PASSWORD"]
    with socket.socket() as port_socket:
        port_socket.bind(("127.0.0.1", 0))
        port = str(port_socket.getsockname()[1])
    base_url = f"http://127.0.0.1:{port}"
    override = tmp_path / "compose.override.yml"
    override.write_text(
        "services:\n"
        "  glitchtip:\n"
        "    networks:\n"
        "      infra:\n"
        f"        aliases:\n          - {network_alias}\n"
        "networks:\n"
        "  infra:\n"
        "    external: true\n"
        f"    name: {project}\n",
        encoding="utf-8",
    )
    compose_args = (
        "-p",
        project,
        "-f",
        str(glitchtip_dir / "docker-compose.yml"),
        "-f",
        str(override),
    )

    try:
        run("docker", "network", "create", project)
        run(
            "docker",
            "run",
            "-d",
            "--name",
            postgres_name,
            "--network",
            project,
            "--network-alias",
            "postgresql",
            "-e",
            "POSTGRES_USER=postgres",
            "-e",
            f"POSTGRES_PASSWORD={password}",
            "postgres:16.14-alpine",
        )
        run(
            "docker",
            "run",
            "-d",
            "--name",
            redis_name,
            "--network",
            project,
            "--network-alias",
            "redis",
            "redis:7.4.2-alpine",
            "redis-server",
            "--requirepass",
            redis_password,
        )

        for _ in range(60):
            ready = run(
                "docker",
                "exec",
                postgres_name,
                "pg_isready",
                "-U",
                "postgres",
                check=False,
            )
            if ready.returncode == 0:
                break
            time.sleep(1)
        else:
            pytest.fail("Temporary PostgreSQL did not become ready")

        for _ in range(30):
            redis_ready = run(
                "docker",
                "exec",
                redis_name,
                "redis-cli",
                "-a",
                redis_password,
                "ping",
                check=False,
            )
            if redis_ready.returncode == 0:
                break
            time.sleep(1)
        else:
            pytest.fail("Temporary Redis did not become ready")

        run(
            "docker",
            "exec",
            postgres_name,
            "psql",
            "-U",
            "postgres",
            "-d",
            "postgres",
            "-v",
            "ON_ERROR_STOP=1",
            "-c",
            "CREATE ROLE glitchtip LOGIN PASSWORD 'ci-test-glitchtip-password'",
        )
        run(
            "docker",
            "exec",
            postgres_name,
            "createdb",
            "-U",
            "postgres",
            "-O",
            "glitchtip",
            "glitchtip",
        )

        test_env = {
            **ci_env,
            "GLITCHTIP_PORT": port,
            "GLITCHTIP_ALLOWED_HOSTS": f"glitchtip.infra.local,{network_alias}",
        }
        docker_compose(
            *compose_args,
            "up",
            "-d",
            "--wait",
            cwd=glitchtip_dir,
            env=test_env,
        )

        local_response = requests.get(base_url, timeout=30)
        local_response.raise_for_status()
        assert "GlitchTip" in local_response.text

        container_result = run(
            "docker",
            "run",
            "--rm",
            "--network",
            project,
            "curlimages/curl:8.12.1",
            "-fsSL",
            "--retry",
            "10",
            "--retry-delay",
            "2",
            "--retry-all-errors",
            f"http://{network_alias}:8000/",
        )
        assert "GlitchTip" in container_result.stdout
    finally:
        docker_compose(*compose_args, "down", "--volumes", check=False)
        run("docker", "rm", "-f", redis_name, check=False)
        run("docker", "rm", "-f", postgres_name, check=False)
        run("docker", "network", "rm", project, check=False)
