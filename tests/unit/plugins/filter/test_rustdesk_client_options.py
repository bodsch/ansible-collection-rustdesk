# -*- coding: utf-8 -*-

# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""Behaviour of the filter bodsch.rustdesk.rustdesk_client_options."""

from __future__ import annotations

import copy

import pytest

from ansible.errors import AnsibleFilterError

from ansible_collections.bodsch.rustdesk.plugins.filter.rustdesk_client import FilterModule

client_options = FilterModule().filters()["rustdesk_client_options"]

FULL = {
    "id_server": "id.example.com",
    "relay_server": "relay.example.com:21117",
    "api_server": "https://api.example.com",
    "key": "VehSbacBBVkDrPtHON8hAS3qQ5htf5JWPvJHPnuXTuE=",
}


def test_maps_server_settings_to_option_names():
    assert client_options(FULL) == {
        "custom-rendezvous-server": "id.example.com",
        "relay-server": "relay.example.com:21117",
        "api-server": "https://api.example.com",
        "key": "VehSbacBBVkDrPtHON8hAS3qQ5htf5JWPvJHPnuXTuE=",
    }


@pytest.mark.parametrize("empty", ["", "   ", None])
def test_empty_server_settings_are_dropped(empty):
    server = dict(FULL, relay_server=empty, api_server=empty)
    assert set(client_options(server)) == {"custom-rendezvous-server", "key"}


def test_missing_server_settings_are_dropped():
    assert client_options({"id_server": "id.example.com"}) == {"custom-rendezvous-server": "id.example.com"}


def test_role_defaults_give_no_options():
    defaults = {"id_server": "", "relay_server": "", "api_server": "", "key": ""}
    assert client_options(defaults, {}) == {}


def test_values_are_strings_and_stripped():
    assert client_options({"id_server": " id.example.com ", "key": 42}) == {
        "custom-rendezvous-server": "id.example.com",
        "key": "42",
    }


def test_options_win_over_server_settings():
    result = client_options(FULL, {"relay-server": "other.example.com"})
    assert result["relay-server"] == "other.example.com"


def test_empty_option_is_kept_because_it_removes_the_option():
    result = client_options(FULL, {"key": "", "direct-server": None})
    assert result["key"] == ""
    assert result["direct-server"] is None


def test_option_values_are_passed_unchanged():
    """Conversion (e.g. booleans to Y / N) is the job of the module, not of the filter."""
    result = client_options({}, {"direct-server": True, "rmem": 0})
    assert result == {"direct-server": True, "rmem": 0}


@pytest.mark.parametrize("server, options", [(None, None), ({}, None), (None, {})])
def test_none_means_empty(server, options):
    assert client_options(server, options) == {}


def test_arguments_are_not_mutated():
    server, options = copy.deepcopy(FULL), {"direct-server": "N"}
    server_before, options_before = copy.deepcopy(server), copy.deepcopy(options)
    client_options(server, options)
    assert server == server_before
    assert options == options_before


def test_unknown_server_key_is_ignored_with_a_warning(monkeypatch):
    from ansible_collections.bodsch.rustdesk.plugins.filter import rustdesk_client

    warnings = []
    monkeypatch.setattr(rustdesk_client.display, "warning", lambda msg, *a, **kw: warnings.append(msg))
    result = client_options({"id_server": "id.example.com", "relay_sever": "typo.example.com"})
    assert result == {"custom-rendezvous-server": "id.example.com"}
    assert len(warnings) == 1
    assert "relay_sever" in warnings[0]


@pytest.mark.parametrize("server, options, where", [
    (["id.example.com"], None, "input"),
    ("id.example.com", None, "input"),
    ({}, ["direct-server"], "options"),
    ({}, "direct-server=N", "options"),
])
def test_wrong_types_fail_with_the_filter_name(server, options, where):
    with pytest.raises(AnsibleFilterError) as exc:
        client_options(server, options)
    assert "rustdesk_client_options" in str(exc.value)
    assert where in str(exc.value)
