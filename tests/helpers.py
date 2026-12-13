from __future__ import annotations

import os
import shutil
import subprocess
from collections.abc import Mapping
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

CI_ENV: dict[str, str] = {
    "PROXY_USER": "proxy",
    "PROXY_PASSWORD": "ci-test-password",
    "POSTGRES_USER": "postgres",
    "POSTGRES_PASSWORD": "ci-test-password",
    "POSTGRES_EXPORTER_PASSWORD": "ci-test-postgres-exporter-password",
    "POSTGRES_PORT": "15432",
    "INIT_HOST": "127.0.0.1",
    "INIT_USERNAME": "admin",
    "INIT_PASSWORD": "ci-test-password",
    "INIT_PORT": "15182",
    "WG_EASY_WEB_PORT": "18121",
    "WG_EASY_WG_PORT": "15182",
    "STATIC_WEB_PORT": "18080",
    "FRESHRSS_PORT": "8081",
    "FRESHRSS_ADMIN_PASSWORD": "ci-test-password",
    "REDIS_PASSWORD": "ci-test-password",
    "REDIS_PORT": "6380",
    "UPTIME_KUMA_PORT": "18083",
    "BESZEL_PORT": "18090",
    "BESZEL_APP_URL": "http://127.0.0.1:18090",
    "PORTAINER_HTTPS_PORT": "19443",
    "BUGSINK_PORT": "18000",
    "BUGSINK_SECRET_KEY": "ci-test-secret-key-at-least-fifty-characters-long-here",
    "BUGSINK_CREATE_SUPERUSER": "admin@example.org:ci-test-password",
    "BUGSINK_DATABASE_URL": "postgresql://postgres:ci-test-password@postgresql:5432/bugsink",
    "GLITCHTIP_PORT": "18001",
    "GLITCHTIP_SECRET_KEY": "ci-test-glitchtip-secret-key-at-least-fifty-characters-long",
    "GLITCHTIP_DATABASE_URL": "postgresql://glitchtip:ci-test-glitchtip-password@postgresql:5432/glitchtip",
    "GLITCHTIP_DOMAIN": "http://glitchtip.infra.local",
    "GLITCHTIP_ALLOWED_HOSTS": "glitchtip.infra.local,glitchtip-ci",
    "GLITCHTIP_CSRF_TRUSTED_ORIGINS": "http://glitchtip.infra.local",
    "GLITCHTIP_REDIS_PASSWORD": "ci-test-password",
    "GLITCHTIP_EMAIL_URL": "consolemail://",
    "GLITCHTIP_DEFAULT_FROM_EMAIL": "glitchtip@example.org",
    "JAEGER_UI_PORT": "18086",
    "JAEGER_UI_USER": "admin",
    "JAEGER_UI_PASSWORD": "ci-test-jaeger-password",
    "JAEGER_OTLP_GRPC_PORT": "14317",
    "JAEGER_OTLP_HTTP_PORT": "14318",
    "PROMETHEUS_PORT": "19090",
    "GRAFANA_PORT": "13000",
    "GRAFANA_ADMIN_USER": "admin",
    "GRAFANA_ADMIN_PASSWORD": "ci-test-grafana-password",
    "CADDY_BIND_ADDRESS": "127.0.0.1",
    "CADDY_HTTP_PORT": "18081",
    "CADDY_HTTPS_PORT": "18443",
    "VPN_IPSEC_PSK": "ci-test-ipsec-psk-twenty-chars",
    "VPN_USER": "ci-vpn-user",
    "VPN_PASSWORD": "ci-test-vpn-password",
    "IPSEC_VPN_IKE_PORT": "1500",
    "IPSEC_VPN_NAT_PORT": "14500",
}


def run(
    *args: str,
    cwd: Path | None = None,
    env: Mapping[str, str] | None = None,
    check: bool = True,
) -> subprocess.CompletedProcess[str]:
    merged_env = os.environ.copy()
    merged_env.update(CI_ENV)
    if env:
        merged_env.update(env)
    return subprocess.run(
        list(args),
        cwd=cwd or REPO_ROOT,
        env=merged_env,
        check=check,
        capture_output=True,
        text=True,
    )


def docker_compose(
    *args: str,
    compose_file: Path | None = None,
    cwd: Path | None = None,
    env: Mapping[str, str] | None = None,
    check: bool = True,
) -> subprocess.CompletedProcess[str]:
    cmd = ["docker", "compose"]
    if compose_file is not None:
        cmd.extend(["-f", str(compose_file)])
    cmd.extend(args)
    return run(*cmd, cwd=cwd, env=env, check=check)


def ensure_infra_network() -> None:
    run("docker", "network", "create", "infra", check=False)


def remove_path(path: Path) -> None:
    if not path.exists():
        return
    try:
        if path.is_dir():
            shutil.rmtree(path)
        else:
            path.unlink()
    except PermissionError:
        parent = path.parent
        run(
            "docker",
            "run",
            "--rm",
            "-v",
            f"{parent}:/target",
            "alpine:3.21",
            "sh",
            "-c",
            f"rm -rf /target/{path.name}",
            check=False,
        )
