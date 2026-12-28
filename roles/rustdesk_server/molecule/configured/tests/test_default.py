from __future__ import annotations, unicode_literals

import pytest
from helper.molecule import get_vars, infra_hosts, local_facts

testinfra_hosts = infra_hosts(host_name="instance")

# --- tests -----------------------------------------------------------------


def _version(host, get_vars):
    version = get_vars.get("rustdesk_server_version")
    if version == "latest":
        version = local_facts(host=host, fact="rustdesk_server").get("version")
    return version


def test_files(host, get_vars):
    """ """
    version = _version(host, get_vars)
    install_dir = f"/usr/local/opt/rustdesk-server/{version}"

    for binary in ["hbbs", "hbbr", "rustdesk-utils"]:
        f = host.file(f"{install_dir}/{binary}")
        assert f.is_file
        assert f.mode == 0o755

        link = host.file(f"/usr/bin/{binary}")
        assert link.is_symlink
        assert link.linked_to == f"{install_dir}/{binary}"

    for unit in ["rustdesk-hbbs", "rustdesk-hbbr"]:
        assert host.file(f"/lib/systemd/system/{unit}.service").is_file
        assert host.file(f"/etc/default/{unit}").is_file


def test_user(host, get_vars):
    """ """
    user = host.user("rustdesk")
    assert user.exists
    assert user.group == "rustdesk"
    assert user.home == "/var/lib/rustdesk-server"


def test_data_directory(host, get_vars):
    """ """
    d = host.file("/var/lib/rustdesk-server")
    assert d.is_directory
    assert d.user == "rustdesk"
    assert d.group == "rustdesk"

    private_key = host.file("/var/lib/rustdesk-server/id_ed25519")
    assert private_key.is_file
    assert private_key.user == "rustdesk"

    public_key = host.file("/var/lib/rustdesk-server/id_ed25519.pub")
    assert public_key.is_file


def test_public_key(host, get_vars):
    """ """
    public_key = host.file("/var/lib/rustdesk-server/id_ed25519.pub").content_string.strip()
    assert len(public_key) > 0

    expected = (get_vars.get("rustdesk_server_keys") or {}).get("public")
    if expected:
        assert public_key == expected

    assert local_facts(host=host, fact="rustdesk_server").get("public_key") == public_key


def test_run_configuration(host, get_vars):
    """ """
    hbbs = get_vars.get("rustdesk_server_hbbs", {})
    content = host.file("/etc/default/rustdesk-hbbs").content_string

    assert f"--port={hbbs.get('port', 21116)}" in content

    relay_servers = hbbs.get("relay_servers", [])
    if relay_servers:
        assert f"--relay-servers={','.join(relay_servers)}" in content

    if hbbs.get("always_use_relay"):
        assert "ALWAYS_USE_RELAY=Y" in content


def test_service(host, get_vars):
    """ """
    for unit in ["rustdesk-hbbs", "rustdesk-hbbr"]:
        service = host.service(unit)
        assert service.is_enabled
        assert service.is_running


def test_listening_sockets(host, get_vars):
    """ """
    hbbs_port = int(get_vars.get("rustdesk_server_hbbs", {}).get("port", 21116))
    hbbr_port = int(get_vars.get("rustdesk_server_hbbr", {}).get("port", 21117))

    sockets = [
        f"tcp://0.0.0.0:{hbbs_port - 1}",
        f"tcp://0.0.0.0:{hbbs_port}",
        f"tcp://0.0.0.0:{hbbs_port + 2}",
        f"udp://0.0.0.0:{hbbs_port}",
        f"tcp://0.0.0.0:{hbbr_port}",
        f"tcp://0.0.0.0:{hbbr_port + 2}",
    ]

    listening = host.socket.get_listening_sockets()

    for spec in sockets:
        proto, _, rest = spec.partition("://")
        port = rest.rsplit(":", 1)[1]
        assert any(
            s.startswith(f"{proto}://") and s.endswith(f":{port}") for s in listening
        ), f"{spec} not listening ({listening})"
