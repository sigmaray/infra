from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

import pytest
import requests

from helpers import REPO_ROOT, docker_compose, ensure_infra_network, remove_path, run

pytestmark = [pytest.mark.reverse_proxy]


def test_docker_compose_config(docker) -> None:
    reverse_proxy_dir = REPO_ROOT / "reverse-proxy"
    env_example = reverse_proxy_dir / ".env.example"
    tmp_path = Path(tempfile.mkdtemp(prefix=".test-reverse-proxy-", dir=REPO_ROOT))
    env_file = tmp_path / "reverse-proxy.env"

    try:
        shutil.copy(env_example, env_file)
        docker_compose(
            "--env-file",
            str(env_file),
            "config",
            "--quiet",
            cwd=reverse_proxy_dir,
            env={"CADDY_ENV_FILE": str(env_file)},
        )
    finally:
        remove_path(tmp_path)


def test_docker_compose_config_local_bind(docker) -> None:
    reverse_proxy_dir = REPO_ROOT / "reverse-proxy"
    env_example = reverse_proxy_dir / ".env.example"
    tmp_path = Path(tempfile.mkdtemp(prefix=".test-reverse-proxy-", dir=REPO_ROOT))
    env_file = tmp_path / "reverse-proxy.env"

    try:
        shutil.copy(env_example, env_file)
        docker_compose(
            "--env-file",
            str(env_file),
            "config",
            "--quiet",
            cwd=reverse_proxy_dir,
            env={
                "CADDY_ENV_FILE": str(env_file),
                "CADDY_BIND_ADDRESS": "127.0.0.1",
            },
        )
    finally:
        remove_path(tmp_path)


def test_caddyfile_validation(docker) -> None:
    reverse_proxy_dir = REPO_ROOT / "reverse-proxy"
    tmp_path = Path(tempfile.mkdtemp(prefix=".test-reverse-proxy-", dir=REPO_ROOT))
    env_file = tmp_path / "reverse-proxy.env"
    caddyfile = tmp_path / "Caddyfile"

    try:
        shutil.copy(reverse_proxy_dir / ".env.example", env_file)
        shutil.copy(reverse_proxy_dir / "Caddyfile.example", caddyfile)
        run(
            "docker",
            "run",
            "--rm",
            "-v",
            f"{caddyfile}:/etc/caddy/Caddyfile:ro",
            "--env-file",
            str(env_file),
            "caddy:2.10.0-alpine",
            "caddy",
            "validate",
            "--config",
            "/etc/caddy/Caddyfile",
        )
    finally:
        remove_path(tmp_path)


@pytest.mark.integration
def test_reverse_proxy_routing_and_upstream_proxy(docker, ci_env) -> None:
    proxy_compose = REPO_ROOT / "3proxy/docker-compose.yml"
    wg_easy_compose = REPO_ROOT / "wg-easy/docker-compose.yml"
    static_web_compose = REPO_ROOT / "static-web/docker-compose.yml"
    reverse_proxy_compose = REPO_ROOT / "reverse-proxy/docker-compose.yml"
    static_web_dir = REPO_ROOT / "static-web"
    wg_easy_dir = REPO_ROOT / "wg-easy"

    proxy_user = ci_env["PROXY_USER"]
    proxy_password = ci_env["PROXY_PASSWORD"]
    http_proxy = f"http://{proxy_user}:{proxy_password}@127.0.0.1:3128"
    socks_proxy = f"{proxy_user}:{proxy_password}@127.0.0.1:1080"
    http_url = f"http://127.0.0.1:{ci_env['CADDY_HTTP_PORT']}"
    tmp_path = Path(tempfile.mkdtemp(prefix=".test-reverse-proxy-", dir=REPO_ROOT))
    env_file = tmp_path / "reverse-proxy.env"
    caddyfile = tmp_path / "Caddyfile"
    shutil.copy(REPO_ROOT / "reverse-proxy/.env.example", env_file)
    env_text = env_file.read_text().replace(
        "WG_EASY_WEB_PORT=51821",
        f"WG_EASY_WEB_PORT={ci_env['WG_EASY_WEB_PORT']}",
    )
    env_file.write_text(env_text)
    shutil.copy(REPO_ROOT / "reverse-proxy/Caddyfile.example", caddyfile)
    reverse_proxy_env = {
        **ci_env,
        "CADDY_ENV_FILE": str(env_file),
        "CADDYFILE_PATH": str(caddyfile),
    }

    try:
        ensure_infra_network()

        run("./scripts/generate-3proxy-cfg.sh", cwd=REPO_ROOT / "3proxy")
        docker_compose("up", "-d", "--wait", compose_file=proxy_compose)
        docker_compose("up", "-d", "--wait", compose_file=wg_easy_compose)

        shutil.copy(
            static_web_dir / "public/index.html.example",
            static_web_dir / "public/index.html",
        )
        docker_compose("up", "-d", "--wait", compose_file=static_web_compose)
        run(
            "docker", "network", "connect", "--alias", "static-web",
            "3proxy_default", "static-web",
        )

        docker_compose(
            "up",
            "-d",
            "--wait",
            compose_file=reverse_proxy_compose,
            env=reverse_proxy_env,
        )

        wg_response = requests.get(
            f"{http_url}/",
            headers={"Host": "wg.infra.local"},
            timeout=30,
        )
        wg_response.raise_for_status()

        static_response = requests.get(
            f"{http_url}/",
            headers={"Host": "static.infra.local"},
            timeout=30,
        )
        static_response.raise_for_status()
        assert "Static Web" in static_response.text

        api_response = requests.get(
            f"{http_url}/api/client",
            headers={"Host": "wg.infra.local"},
            auth=(ci_env["INIT_USERNAME"], ci_env["INIT_PASSWORD"]),
            timeout=30,
        )
        api_response.raise_for_status()
        assert isinstance(api_response.json(), list)

        curl_retry = ["--retry", "5", "--retry-delay", "2", "--retry-all-errors"]
        for proxy_args in (
            ["-x", http_proxy],
            ["--socks5-hostname", socks_proxy],
        ):
            result = run("curl", "-fsS", *curl_retry, *proxy_args, "http://static-web/")
            assert "Static Web" in result.stdout
    finally:
        docker_compose("down", compose_file=reverse_proxy_compose, check=False)
        docker_compose("down", compose_file=static_web_compose, check=False)
        docker_compose("down", compose_file=wg_easy_compose, check=False)
        run(
            "docker", "network", "disconnect", "3proxy_default", "static-web",
            check=False,
        )
        docker_compose("down", compose_file=proxy_compose, check=False)
        remove_path(wg_easy_dir / "data")
        remove_path(tmp_path)
