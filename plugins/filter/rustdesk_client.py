# python 3 headers, required if submitting to Ansible

from __future__ import absolute_import, division, print_function

__metaclass__ = type

from ansible.errors import AnsibleFilterError
from ansible.utils.display import Display

display = Display()

DOCUMENTATION = r"""
name: rustdesk_client_options
author: Bodo 'bodsch' Schulz (@bodsch) <bodo@boone-schulz.de>
version_added: 1.0.0
short_description: Build the option dictionary for the RustDesk client
description:
  - Translates the server settings of the C(rustdesk_client) role into RustDesk
    client options and merges additional options on top.
  - "Mapping: C(id_server) -> C(custom-rendezvous-server),
    C(relay_server) -> C(relay-server), C(api_server) -> C(api-server),
    C(key) -> C(key)."
  - Server settings that are empty or not set are dropped, so the client keeps
    its current value for them. Unknown keys are ignored with a warning.
  - Additional options are taken over unchanged and win over the server
    settings. An empty value there is kept, because it removes the option on
    the client.
positional: options
options:
  _input:
    description:
      - The server settings (C(id_server), C(relay_server), C(api_server), C(key)).
    type: dict
    required: true
  options:
    description:
      - Additional RustDesk options.
    type: dict
    default: {}
"""

EXAMPLES = r"""
# rustdesk_client_server:
#   id_server: rustdesk.example.com
#   relay_server: ""
#   key: "VehSbacBBVkDrPtHON8hAS3qQ5htf5JWPvJHPnuXTuE="
# rustdesk_client_options:
#   direct-server: "N"
#
# result:
#   custom-rendezvous-server: rustdesk.example.com
#   key: "VehSbacBBVkDrPtHON8hAS3qQ5htf5JWPvJHPnuXTuE="
#   direct-server: "N"
_rustdesk_client_options: >-
  {{ rustdesk_client_server
     | bodsch.rustdesk.rustdesk_client_options(rustdesk_client_options) }}
"""

RETURN = r"""
_value:
  description: RustDesk option names mapped to their values.
  type: dict
"""

# role variable -> RustDesk option name
SERVER_OPTION_MAP = {
    "id_server": "custom-rendezvous-server",
    "relay_server": "relay-server",
    "api_server": "api-server",
    "key": "key",
}


class FilterModule(object):
    """Filters of the bodsch.rustdesk collection."""

    def filters(self):
        return {
            "rustdesk_client_options": self.client_options,
        }

    def client_options(self, server, options=None):
        """
        Build the RustDesk option dictionary from the role settings.

        Args:
            server: ``rustdesk_client_server`` of the role. Empty or ``None``
                values are dropped, unknown keys produce a warning.
            options: additional RustDesk options. They are merged last and
                kept as they are, an empty value removes the option.

        Returns:
            dict: RustDesk option name -> value.

        Raises:
            AnsibleFilterError: if ``server`` or ``options`` is not a dict.

        Example::

            {{ rustdesk_client_server
               | bodsch.rustdesk.rustdesk_client_options(rustdesk_client_options) }}
        """
        display.vv(f"rustdesk_client_options({server}, {options})")

        server = server or {}
        options = options or {}

        if not isinstance(server, dict):
            raise AnsibleFilterError(
                f"rustdesk_client_options expects a dict as input, got {type(server).__name__}"
            )
        if not isinstance(options, dict):
            raise AnsibleFilterError(
                f"rustdesk_client_options expects a dict as options, got {type(options).__name__}"
            )

        unknown = sorted(set(server) - set(SERVER_OPTION_MAP))
        if unknown:
            display.warning(
                f"rustdesk_client_server: unknown keys ignored: {', '.join(unknown)}"
            )

        result = {}
        for name, option in SERVER_OPTION_MAP.items():
            value = server.get(name)
            if value is None:
                continue
            value = str(value).strip()
            if value:
                result[option] = value

        result.update(options)

        return result
