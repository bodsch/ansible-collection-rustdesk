from __future__ import annotations, unicode_literals

import pytest
from helper.molecule import get_vars, infra_hosts, local_facts

testinfra_hosts = infra_hosts(host_name="instance")

# --- tests -----------------------------------------------------------------


def test_package(host, get_vars):
    """ """
    version = get_vars.get("rustdesk_client_version")
    if version == "latest":
        version = local_facts(host=host, fact="rustdesk_client").get("version")

    package = host.package("rustdesk")
    assert package.is_installed
    assert package.version.split("-")[0] == version


def test_files(host, get_vars):
    """ """
    assert host.file("/usr/bin/rustdesk").exists


def test_service(host, get_vars):
    """ """
    service = host.service("rustdesk")
    assert service.is_enabled
    assert service.is_running


def test_options(host, get_vars):
    """ """
    server = get_vars.get("rustdesk_client_server", {})
    options = {
        "custom-rendezvous-server": server.get("id_server", ""),
        "relay-server": server.get("relay_server", ""),
        "api-server": server.get("api_server", ""),
        "key": server.get("key", ""),
    }
    options = {k: v for k, v in options.items() if v}
    options.update(get_vars.get("rustdesk_client_options") or {})

    with host.sudo():
        for name, value in options.items():
            cmd = host.run(f"/usr/bin/rustdesk --option {name}")
            assert cmd.rc == 0
            lines = [line for line in cmd.stdout.splitlines() if line.strip()]
            current = lines[-1].strip() if lines else ""
            assert current == str(value), f"option {name}: '{current}' != '{value}'"
