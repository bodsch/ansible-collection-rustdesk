#!/usr/bin/python
# -*- coding: utf-8 -*-

# (c) 2026, Bodo Schulz <bodo@boone-schulz.de>
# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

from __future__ import absolute_import, division, print_function

import hashlib
import hmac
import os
import secrets
import tempfile
from typing import Any, Dict, List, Optional, Tuple

from ansible.module_utils.basic import AnsibleModule

__metaclass__ = type

DOCUMENTATION = r"""
---
module: rustdesk_client_config
author: Bodo 'bodsch' Schulz (@bodsch) <bodo@boone-schulz.de>
version_added: 1.0.0

short_description: Configure an installed RustDesk client through its command line interface.
description:
  - Reads and sets RustDesk options (for example the ID server, the relay server and the
    public key of a self-hosted RustDesk server) with C(rustdesk --option).
  - Only options whose current value differs from the requested value are written,
    so the module is idempotent and supports check mode.
  - With C(--diff) the old and new values of the changed options are shown.
    The password is never part of the diff.
  - Optionally sets the permanent password with C(rustdesk --password). RustDesk can not
    report the current password, so the module stores a salted PBKDF2 hash of the last
    password it has set in O(password_state_file) and only sets the password again when
    the requested password differs from it.
  - Must run as root on a host where RustDesk is installed below C(/usr).
notes:
  - Setting the permanent password needs a running RustDesk service that answers on its
    IPC socket. On hosts without any graphical session this may fail.
  - Changing options of a running service may require a restart of the C(rustdesk)
    service to take effect.
options:
  binary:
    description:
      - Path to the RustDesk binary.
    type: path
    default: /usr/bin/rustdesk
  options:
    description:
      - RustDesk options to set, as a mapping of option name to value.
      - An empty value (or C(null)) removes the option.
      - Booleans are written as C(Y) / C(N), the values RustDesk uses for its switches.
        Numbers are written as strings. Lists and dictionaries are rejected.
      - "Common options: C(custom-rendezvous-server), C(relay-server), C(api-server), C(key)."
    type: dict
    default: {}
  password:
    description:
      - Permanent password for unattended access.
      - Leave empty to keep the password untouched.
    type: str
    required: false
  password_state_file:
    description:
      - File in which the salted hash of the last set password is stored.
    type: path
    default: /var/lib/rustdesk-client/permanent_password
"""

EXAMPLES = r"""
- name: use a self-hosted RustDesk server
  bodsch.rustdesk.rustdesk_client_config:
    options:
      custom-rendezvous-server: rustdesk.example.com
      relay-server: rustdesk.example.com
      key: "OeVuKk5nlHiXp+APNn0Y3pC1Iwpwn44JGqrQCsWqmBw="

- name: set the permanent password
  bodsch.rustdesk.rustdesk_client_config:
    password: "{{ vault_rustdesk_password }}"
  no_log: true

- name: remove a previously set option
  bodsch.rustdesk.rustdesk_client_config:
    options:
      direct-server: ""
"""

RETURN = r"""
changed:
  description: Whether any option or the password was changed.
  type: bool
  returned: always
  sample: true
changed_options:
  description: Names of the options that were changed (or would be changed in check mode).
  type: list
  elements: str
  returned: always
  sample:
    - custom-rendezvous-server
    - key
password_changed:
  description: Whether the permanent password was changed (or would be changed in check mode).
  type: bool
  returned: always
  sample: false
id:
  description:
    - The RustDesk ID of this host (output of C(rustdesk --get-id)).
    - An empty string if the ID could not be determined.
  type: str
  returned: always
  sample: "123456789"
"""

# messages written by RustDesk to stdout when a CLI command was refused
_REFUSED_MESSAGES = (
    "Installation and administrative privileges required!",
    "Settings are disabled!",
    "Changing permanent password is disabled!",
)

_PBKDF2_ITERATIONS = 200000


class RustDeskClientConfig:
    """
    Idempotent configuration of a RustDesk client via ``rustdesk --option`` and
    ``rustdesk --password``.
    """

    def __init__(self, module: AnsibleModule) -> None:
        self.module = module
        self.binary: str = module.params.get("binary")
        self.options: Dict[str, str] = {
            str(k): self._option_value(str(k), v)
            for k, v in (module.params.get("options") or {}).items()
        }
        self.password: Optional[str] = module.params.get("password")
        self.password_state_file: str = module.params.get("password_state_file")

    # ------------------------------------------------------------------------------------------

    def run(self) -> dict:
        if not os.path.isfile(self.binary) or not os.access(self.binary, os.X_OK):
            return dict(
                failed=True,
                changed=False,
                msg=f"RustDesk binary '{self.binary}' not found or not executable.",
            )

        changed_options, before, after = self._apply_options()
        password_changed = self._apply_password()

        result = dict(
            failed=False,
            changed=bool(changed_options) or password_changed,
            changed_options=changed_options,
            password_changed=password_changed,
            id=self._get_id(),
        )
        # the password is never part of the diff, only the options
        if self.module._diff and changed_options:
            result["diff"] = dict(before=before, after=after)

        return result

    def _option_value(self, name: str, value: Any) -> str:
        """
        Convert an option value to the string RustDesk stores.

        RustDesk evaluates its switches as "Y" / "N" (str(True) would be "True",
        which RustDesk reads as "off" for most switches). None means "remove".
        """
        if value is None:
            return ""
        if isinstance(value, bool):
            return "Y" if value else "N"
        if isinstance(value, (str, int, float)):
            return str(value)
        self.module.fail_json(
            msg=f"option '{name}': value must be a string, number or boolean, got {type(value).__name__}."
        )
        return ""  # not reached, fail_json exits

    # ------------------------------------------------------------------------------------------

    def _exec(self, args: List[str], check_rc: bool = True) -> Tuple[int, str, str]:
        cmd = [self.binary] + args
        rc, out, err = self.module.run_command(cmd, check_rc=False)

        output = f"{out or ''}\n{err or ''}"
        if 'Failed to load "librustdesk.so"' in output:
            self.module.fail_json(
                msg="rustdesk can not load librustdesk.so, probably a shared library is missing.",
                rc=rc,
                stdout=out,
                stderr=err,
            )

        for line in (out or "").splitlines():
            if line.strip() in _REFUSED_MESSAGES:
                self.module.fail_json(
                    msg=f"rustdesk refused '{args[0]}': {line.strip()}",
                    rc=rc,
                    stdout=out,
                    stderr=err,
                )

        if check_rc and rc != 0:
            self.module.fail_json(
                msg=f"rustdesk '{args[0]}' failed with rc {rc}",
                rc=rc,
                stdout=out,
                stderr=err,
            )
        return rc, out or "", err or ""

    @staticmethod
    def _last_line(output: str) -> str:
        lines = [line for line in output.splitlines() if line.strip()]
        return lines[-1].strip() if lines else ""

    def _get_option(self, name: str) -> str:
        dummy_rc, out, dummy_err = self._exec(["--option", name])
        return self._last_line(out)

    def _set_option(self, name: str, value: str) -> None:
        self._exec(["--option", name, value])

    def _get_id(self) -> str:
        rc, out, dummy_err = self._exec(["--get-id"], check_rc=False)
        return self._last_line(out) if rc == 0 else ""

    # ------------------------------------------------------------------------------------------

    def _apply_options(self) -> Tuple[List[str], Dict[str, str], Dict[str, str]]:
        """
        Set every option whose current value differs.

        Returns:
            the names of the changed options and their values before and after.
        """
        changed: List[str] = []
        before: Dict[str, str] = {}
        after: Dict[str, str] = {}

        for name, value in sorted(self.options.items()):
            current = self._get_option(name)
            if current == value:
                continue

            changed.append(name)
            before[name] = current
            after[name] = value
            if self.module.check_mode:
                continue

            self._set_option(name, value)

            new_value = self._get_option(name)
            if new_value != value:
                self.module.fail_json(
                    msg=f"option '{name}' could not be set (expected '{value}', got '{new_value}')."
                )

        return changed, before, after

    # ------------------------------------------------------------------------------------------

    @staticmethod
    def _hash_password(password: str, salt: str) -> str:
        digest = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), salt.encode("utf-8"), _PBKDF2_ITERATIONS
        )
        return digest.hex()

    def _password_unchanged(self, password: str) -> bool:
        try:
            with open(self.password_state_file, "r", encoding="utf-8") as fh:
                content = fh.read().strip()
        except OSError:
            return False

        salt, dummy_sep, stored = content.partition("$")
        if not salt or not stored:
            return False

        return hmac.compare_digest(self._hash_password(password, salt), stored)

    def _write_password_state(self, password: str) -> None:
        """
        Store salt and hash of the password atomically with mode 0600.

        mkstemp creates the temporary file with 0600 in the target directory and
        os.replace swaps it in, so an existing file with wider permissions is
        replaced instead of rewritten in place.
        """
        salt = secrets.token_hex(16)
        directory = os.path.dirname(os.path.abspath(self.password_state_file))
        tmp_path = None
        try:
            os.makedirs(directory, mode=0o700, exist_ok=True)
            fd, tmp_path = tempfile.mkstemp(dir=directory, prefix=".permanent_password.")
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(f"{salt}${self._hash_password(password, salt)}\n")
            os.replace(tmp_path, self.password_state_file)
            tmp_path = None
        except OSError as exc:
            self.module.fail_json(
                msg=(
                    "the permanent password was set, but its state could not be written to "
                    f"'{self.password_state_file}': {exc.strerror or exc}"
                )
            )
        finally:
            if tmp_path and os.path.exists(tmp_path):
                os.unlink(tmp_path)

    def _apply_password(self) -> bool:
        if not self.password:
            return False

        if self._password_unchanged(self.password):
            return False

        if self.module.check_mode:
            return True

        dummy_rc, out, err = self._exec(["--password", self.password])

        if "Done!" not in out:
            self.module.fail_json(
                msg="the permanent password could not be set. Is the rustdesk service running?",
                stdout=out,
                stderr=err,
            )

        self._write_password_state(self.password)
        return True


def main() -> None:
    args = dict(
        binary=dict(required=False, type="path", default="/usr/bin/rustdesk"),
        options=dict(required=False, type="dict", default={}),
        password=dict(required=False, type="str", no_log=True),
        password_state_file=dict(
            required=False,
            type="path",
            default="/var/lib/rustdesk-client/permanent_password",
            no_log=False,
        ),
    )

    module = AnsibleModule(
        argument_spec=args,
        supports_check_mode=True,
    )

    result = RustDeskClientConfig(module).run()

    if result.get("failed"):
        module.fail_json(**result)

    module.exit_json(**result)


if __name__ == "__main__":
    main()
