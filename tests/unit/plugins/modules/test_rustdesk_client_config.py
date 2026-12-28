# -*- coding: utf-8 -*-

# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""Behaviour of bodsch.rustdesk.rustdesk_client_config.

Only the transport (run_command) is faked. FakeRustDesk implements what the real
rustdesk 1.5 CLI does when it runs as root next to a running service:

- ``--option <k>`` prints the stored value (empty line when unset)
- ``--option <k> <v>`` stores the value verbatim; an empty value removes the option
- ``--password <pw>`` prints "Done!" only when the service answers on its IPC socket
- ``--get-id`` prints the ID
- without root it prints "Installation and administrative privileges required!" and rc 0
- with a missing shared library it prints 'Failed to load "librustdesk.so"' and rc 0
  (the real binary does not signal these errors through the exit code)
"""

from __future__ import annotations

import os
import stat

import pytest

from ansible_collections.bodsch.rustdesk.plugins.modules import rustdesk_client_config as mod
from ansible_collections.bodsch.rustdesk.plugins.modules.rustdesk_client_config import RustDeskClientConfig


class FakeRustDesk:
    def __init__(self, options=None, service_running=True, root=True, broken_lib=False, rustdesk_id="123456789"):
        self.options = dict(options or {})
        self.service_running = service_running
        self.root = root
        self.broken_lib = broken_lib
        self.rustdesk_id = rustdesk_id
        self.password = None
        self.calls = []

    def __call__(self, cmd):
        args = list(cmd[1:])
        self.calls.append(args)
        if self.broken_lib:
            return 0, "", 'Failed to load "librustdesk.so": libpulse.so.0: cannot open shared object file\n'
        if not self.root:
            return 0, "Installation and administrative privileges required!\n", ""
        if args[0] == "--option" and len(args) == 2:
            return 0, f"{self.options.get(args[1], '')}\n", ""
        if args[0] == "--option" and len(args) == 3:
            if args[2] == "":
                self.options.pop(args[1], None)
            else:
                self.options[args[1]] = args[2]
            return 0, "", ""
        if args[0] == "--password":
            if not self.service_running:
                return 0, "", ""
            self.password = args[1]
            return 0, "Done!\n", ""
        if args[0] == "--get-id":
            return 0, f"{self.rustdesk_id}\n", ""
        raise AssertionError(f"unexpected rustdesk call {args}")

    def set_calls(self):
        return [c for c in self.calls if (c[0] == "--option" and len(c) == 3) or c[0] == "--password"]


class FakeModule:
    def __init__(self, params, rustdesk, check_mode=False, diff=False):
        self.params = params
        self.check_mode = check_mode
        self._diff = diff
        self.rustdesk = rustdesk
        self.fail_args = None

    def run_command(self, cmd, check_rc=False, **kwargs):
        assert isinstance(cmd, list), "run_command must get a list, not a shell string"
        return self.rustdesk(cmd)

    def fail_json(self, **kwargs):
        self.fail_args = kwargs
        raise SystemExit(kwargs.get("msg"))


@pytest.fixture
def binary(tmp_path):
    path = tmp_path / "rustdesk"
    path.write_text("#!/bin/sh\n")
    path.chmod(0o755)
    return str(path)


def make(binary, tmp_path, rustdesk, check_mode=False, diff=False, **params):
    full = dict(
        binary=binary,
        options={},
        password=None,
        password_state_file=str(tmp_path / "state" / "permanent_password"),
    )
    full.update(params)
    module = FakeModule(full, rustdesk, check_mode=check_mode, diff=diff)
    return module, RustDeskClientConfig(module)


# --- options -------------------------------------------------------------------------------


def test_sets_only_differing_options(binary, tmp_path):
    rd = FakeRustDesk(options={"relay-server": "relay.example.com"})
    module, cfg = make(binary, tmp_path, rd, options={
        "relay-server": "relay.example.com",
        "custom-rendezvous-server": "id.example.com",
    })
    result = cfg.run()
    assert result["changed"] is True
    assert result["changed_options"] == ["custom-rendezvous-server"]
    assert rd.options["custom-rendezvous-server"] == "id.example.com"
    assert rd.set_calls() == [["--option", "custom-rendezvous-server", "id.example.com"]]


def test_second_run_is_idempotent(binary, tmp_path):
    rd = FakeRustDesk()
    opts = {"custom-rendezvous-server": "id.example.com", "key": "abc="}
    make(binary, tmp_path, rd, options=opts)[1].run()
    rd.calls.clear()
    result = make(binary, tmp_path, rd, options=opts)[1].run()
    assert result["changed"] is False
    assert result["changed_options"] == []
    assert rd.set_calls() == []


def test_empty_value_removes_option(binary, tmp_path):
    rd = FakeRustDesk(options={"direct-server": "Y"})
    result = make(binary, tmp_path, rd, options={"direct-server": ""})[1].run()
    assert result["changed_options"] == ["direct-server"]
    assert "direct-server" not in rd.options


@pytest.mark.parametrize("value, stored", [(True, "Y"), (False, "N")])
def test_boolean_values_become_y_and_n(binary, tmp_path, value, stored):
    """RustDesk evaluates its switches as "Y" / "N"; str(True) == "True" would mean "off"."""
    rd = FakeRustDesk()
    make(binary, tmp_path, rd, options={"direct-server": value})[1].run()
    assert rd.options["direct-server"] == stored


def test_integer_value_is_stored_as_string(binary, tmp_path):
    rd = FakeRustDesk()
    make(binary, tmp_path, rd, options={"rmem": 0, "custom-port": 21116})[1].run()
    assert rd.options["custom-port"] == "21116"
    assert rd.options["rmem"] == "0"


@pytest.mark.parametrize("value", [["a", "b"], {"a": 1}])
def test_structured_value_fails(binary, tmp_path, value):
    rd = FakeRustDesk()
    module = FakeModule(dict(binary=binary, options={"x": value}, password=None,
                             password_state_file=str(tmp_path / "pw")), rd)
    with pytest.raises(SystemExit):
        RustDeskClientConfig(module).run()
    assert "'x'" in module.fail_args["msg"]
    assert rd.set_calls() == []


def test_check_mode_reports_but_does_not_set(binary, tmp_path):
    rd = FakeRustDesk(options={"key": "old"})
    result = make(binary, tmp_path, rd, check_mode=True, options={"key": "new"})[1].run()
    assert result["changed"] is True
    assert result["changed_options"] == ["key"]
    assert rd.options["key"] == "old"
    assert rd.set_calls() == []


def test_diff_shows_before_and_after_of_changed_options(binary, tmp_path):
    rd = FakeRustDesk(options={"key": "old", "relay-server": "r"})
    result = make(binary, tmp_path, rd, diff=True, options={"key": "new", "relay-server": "r"})[1].run()
    assert result["diff"] == {"before": {"key": "old"}, "after": {"key": "new"}}


def test_no_diff_without_diff_mode(binary, tmp_path):
    rd = FakeRustDesk(options={"key": "old"})
    result = make(binary, tmp_path, rd, options={"key": "new"})[1].run()
    assert "diff" not in result


def test_option_that_does_not_stick_fails(binary, tmp_path):
    class Ignoring(FakeRustDesk):
        def __call__(self, cmd):
            if cmd[1:2] == ["--option"] and len(cmd) == 4:
                self.calls.append(list(cmd[1:]))
                return 0, "", ""
            return super().__call__(cmd)

    module, cfg = make(binary, tmp_path, Ignoring(), options={"key": "new"})
    with pytest.raises(SystemExit):
        cfg.run()
    assert "could not be set" in module.fail_args["msg"]


# --- errors of the CLI -------------------------------------------------------------------


def test_missing_binary_fails(tmp_path):
    rd = FakeRustDesk()
    module, cfg = make(str(tmp_path / "missing"), tmp_path, rd, options={"key": "x"})
    result = cfg.run()
    assert result["failed"] is True
    assert "not found" in result["msg"]
    assert rd.calls == []


def test_refused_without_root_fails(binary, tmp_path):
    module, cfg = make(binary, tmp_path, FakeRustDesk(root=False), options={"key": "x"})
    with pytest.raises(SystemExit):
        cfg.run()
    assert "administrative privileges" in module.fail_args["msg"]


def test_broken_shared_library_fails(binary, tmp_path):
    module, cfg = make(binary, tmp_path, FakeRustDesk(broken_lib=True), options={"key": "x"})
    with pytest.raises(SystemExit):
        cfg.run()
    assert "librustdesk.so" in module.fail_args["msg"]


def test_id_is_returned(binary, tmp_path):
    result = make(binary, tmp_path, FakeRustDesk(rustdesk_id="987"))[1].run()
    assert result["id"] == "987"
    assert result["changed"] is False


# --- password ----------------------------------------------------------------------------


def test_password_is_set_once(binary, tmp_path):
    rd = FakeRustDesk()
    result = make(binary, tmp_path, rd, password="s3cret")[1].run()
    assert result["password_changed"] is True
    assert rd.password == "s3cret"

    rd.calls.clear()
    result = make(binary, tmp_path, rd, password="s3cret")[1].run()
    assert result["password_changed"] is False
    assert rd.set_calls() == []


def test_changed_password_is_set_again(binary, tmp_path):
    rd = FakeRustDesk()
    make(binary, tmp_path, rd, password="one")[1].run()
    result = make(binary, tmp_path, rd, password="two")[1].run()
    assert result["password_changed"] is True
    assert rd.password == "two"


def test_password_state_file_holds_no_plaintext_and_is_private(binary, tmp_path):
    rd = FakeRustDesk()
    module, cfg = make(binary, tmp_path, rd, password="s3cret")
    cfg.run()
    path = module.params["password_state_file"]
    assert "s3cret" not in open(path, encoding="utf-8").read()
    assert stat.S_IMODE(os.stat(path).st_mode) == 0o600


def test_existing_world_readable_state_file_is_made_private(binary, tmp_path):
    rd = FakeRustDesk()
    module, cfg = make(binary, tmp_path, rd, password="one")
    path = module.params["password_state_file"]
    os.makedirs(os.path.dirname(path))
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("garbage\n")
    os.chmod(path, 0o644)
    cfg.run()
    assert stat.S_IMODE(os.stat(path).st_mode) == 0o600


def test_password_check_mode_does_not_set(binary, tmp_path):
    rd = FakeRustDesk()
    module, cfg = make(binary, tmp_path, rd, check_mode=True, password="s3cret")
    result = cfg.run()
    assert result["password_changed"] is True
    assert rd.password is None
    assert not os.path.exists(module.params["password_state_file"])


def test_password_without_service_fails_and_keeps_no_state(binary, tmp_path):
    rd = FakeRustDesk(service_running=False)
    module, cfg = make(binary, tmp_path, rd, password="s3cret")
    with pytest.raises(SystemExit):
        cfg.run()
    assert "service running" in module.fail_args["msg"]
    assert not os.path.exists(module.params["password_state_file"])


def test_unwritable_state_file_fails_cleanly(binary, tmp_path):
    rd = FakeRustDesk()
    blocker = tmp_path / "blocker"
    blocker.write_text("a file, not a directory\n")
    module, cfg = make(binary, tmp_path, rd, password="s3cret",
                       password_state_file=str(blocker / "permanent_password"))
    with pytest.raises(SystemExit):
        cfg.run()
    assert "permanent_password" in module.fail_args["msg"]
    assert "s3cret" not in str(module.fail_args)


def test_password_never_appears_in_the_result(binary, tmp_path):
    result = make(binary, tmp_path, FakeRustDesk(), password="s3cret", diff=True)[1].run()
    assert "s3cret" not in repr(result)


# --- end to end through AnsibleModule -----------------------------------------------------


def test_main_through_ansible_module(binary, tmp_path, monkeypatch):
    """argspec parsing and exit_json, with only run_command faked."""
    import json
    from ansible.module_utils import basic

    rd = FakeRustDesk()
    args = dict(binary=binary, options={"direct-server": True, "key": "abc="},
                password_state_file=str(tmp_path / "pw"))

    try:
        from ansible.module_utils.testing import patch_module_args
    except ImportError:  # ansible-core < 2.19
        patch_module_args = None
        monkeypatch.setattr(basic, "_ANSIBLE_ARGS", json.dumps({"ANSIBLE_MODULE_ARGS": args}).encode())

    class Exit(Exception):
        pass

    captured = {}

    def exit_json(self, **kwargs):
        captured.update(kwargs)
        raise Exit()

    def fail_json(self, **kwargs):
        captured.update(kwargs, failed=True)
        raise Exit()

    monkeypatch.setattr(basic.AnsibleModule, "exit_json", exit_json)
    monkeypatch.setattr(basic.AnsibleModule, "fail_json", fail_json)
    monkeypatch.setattr(basic.AnsibleModule, "run_command", lambda self, cmd, **kw: rd(cmd))

    with pytest.raises(Exit):
        if patch_module_args:
            with patch_module_args(args):
                mod.main()
        else:
            mod.main()

    assert not captured.get("failed"), captured
    assert captured["changed_options"] == ["direct-server", "key"]
    assert rd.options == {"direct-server": "Y", "key": "abc="}
