from __future__ import annotations

import json
import re
import shutil
import socket
import time
import uuid
from pathlib import Path

import pytest
import requests

from helpers import REPO_ROOT, docker_compose, ensure_infra_network

pytestmark = [pytest.mark.file_browsers]
STACK_DIR = REPO_ROOT / "file-browsers"


def _free_port() -> int:
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        return int(server.getsockname()[1])


def test_docker_compose_config_has_shared_workspace_and_local_ports(ci_env) -> None:
    result = docker_compose(
        "config", "--format", "json", cwd=STACK_DIR, env=ci_env
    )
    config = json.loads(result.stdout)
    services = config["services"]

    filegator_mounts = services["filegator"]["volumes"]
    code_mounts = services["code-server"]["volumes"]
    filegator_workspace = next(
        mount["source"]
        for mount in filegator_mounts
        if mount["target"] == "/var/www/filegator/repository"
    )
    code_workspace = next(
        mount["source"] for mount in code_mounts if mount["target"] == "/workspace"
    )
    assert filegator_workspace == code_workspace

    assert services["filegator"]["ports"][0]["host_ip"] == "127.0.0.1"
    assert services["code-server"]["ports"][0]["host_ip"] == "127.0.0.1"
    assert services["code-server"]["environment"]["PASSWORD"]


@pytest.fixture(scope="module")
def running_file_browsers(docker, ci_env, tmp_path_factory):
    workspace = tmp_path_factory.mktemp("file-browsers-workspace")
    config_dir = tmp_path_factory.mktemp("file-browsers-config")
    shared_file = workspace / "shared-test-file.txt"
    shared_file.write_text("created before either app starts\n", encoding="utf-8")
    shared_file.chmod(0o666)
    workspace.chmod(0o777)
    config_dir.chmod(0o777)

    project = f"file-browsers-test-{uuid.uuid4().hex[:8]}"
    filegator_port = _free_port()
    code_server_port = _free_port()
    env = {
        "COMPOSE_PROJECT_NAME": project,
        "FILEGATOR_CONTAINER_NAME": f"{project}-filegator",
        "CODE_SERVER_CONTAINER_NAME": f"{project}-code-server",
        "FILE_BROWSERS_WORKSPACE_DIR": str(workspace),
        "FILE_BROWSERS_CONFIG_DIR": str(config_dir),
        "FILE_BROWSERS_UID": "33",
        "FILE_BROWSERS_GID": "33",
        "FILE_BROWSERS_BIND_ADDRESS": "127.0.0.1",
        "FILEGATOR_PORT": str(filegator_port),
        "CODE_SERVER_PORT": str(code_server_port),
        "CODE_SERVER_PASSWORD": ci_env["CODE_SERVER_PASSWORD"],
    }
    ensure_infra_network()

    try:
        docker_compose("up", "-d", "--wait", "--wait-timeout", "180", cwd=STACK_DIR, env=env)
        apps = {
            "workspace": workspace,
            "shared_file": shared_file,
            "filegator_url": f"http://127.0.0.1:{filegator_port}",
            "code_server_url": f"http://127.0.0.1:{code_server_port}",
            "code_server_password": env["CODE_SERVER_PASSWORD"],
        }
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            try:
                filegator_response = requests.get(apps["filegator_url"], timeout=2)
                code_response = requests.get(apps["code_server_url"], timeout=2)
                if filegator_response.status_code == 200 and code_response.status_code == 200:
                    break
            except requests.RequestException:
                time.sleep(1)
        else:
            raise AssertionError("FileGator and code-server did not become reachable")

        yield apps
    finally:
        docker_compose("down", "--volumes", cwd=STACK_DIR, env=env, check=False)


@pytest.mark.integration
def test_both_apps_serve_the_shared_workspace(running_file_browsers) -> None:
    apps = running_file_browsers
    filegator_response = requests.get(apps["filegator_url"], timeout=15)
    code_response = requests.get(apps["code_server_url"], timeout=15)

    assert filegator_response.status_code == 200
    assert "filegator" in filegator_response.text.lower()
    assert code_response.status_code == 200
    assert "code-server" in code_response.text.lower()
    assert apps["shared_file"].read_text(encoding="utf-8") == "created before either app starts\n"


@pytest.mark.integration
def test_playwright_auth_and_open_shared_file(running_file_browsers) -> None:
    playwright_module = pytest.importorskip(
        "playwright.sync_api", reason="install test extras with `pip install -e .[test]`"
    )
    sync_playwright = playwright_module.sync_playwright

    apps = running_file_browsers
    with sync_playwright() as playwright:
        try:
            browser = playwright.chromium.launch(headless=True)
        except Exception as default_error:  # Browser binaries are installed separately from the package.
            system_chromium = shutil.which("chromium") or shutil.which("chromium-browser")
            if system_chromium is None:
                pytest.skip(f"Playwright Chromium is unavailable: {default_error}")
            try:
                browser = playwright.chromium.launch(
                    headless=True,
                    executable_path=system_chromium,
                )
            except Exception as system_error:
                pytest.skip(f"System Chromium cannot be used by Playwright: {system_error}")

        try:
            page = browser.new_page()

            page.goto(apps["filegator_url"], wait_until="domcontentloaded")
            text_inputs = page.locator('input:not([type="password"])')
            text_inputs.first.fill("admin")
            page.locator('input[type="password"]').first.fill("admin123")
            page.get_by_role("button", name=re.compile(r"log\s?in", re.I)).click()
            page.get_by_text("shared-test-file.txt", exact=True).wait_for(timeout=20_000)

            page.goto(apps["code_server_url"], wait_until="domcontentloaded")
            password_input = page.locator('input[type="password"]').first
            password_input.wait_for(timeout=20_000)
            password_input.fill(apps["code_server_password"])
            password_input.press("Enter")
            page.get_by_text("shared-test-file.txt", exact=True).first.wait_for(timeout=60_000)
            page.get_by_text("shared-test-file.txt", exact=True).first.dblclick()
            page.get_by_text("created before either app starts").wait_for(timeout=30_000)
        finally:
            browser.close()
