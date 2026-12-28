# -*- coding: utf-8 -*-

# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""Every filter has documentation for ansible-doc, and it matches the filter's signature.

The documentation is a DOCUMENTATION string in the filter's Python file with C(name)
equal to the filter name. C(_input) is the piped value (the first argument); every other
parameter of the filter function must be documented as an option, and an option is
C(required) exactly when the parameter has no default.
"""

from __future__ import annotations

import importlib
import inspect

import pytest
import yaml

from ansible_collections.bodsch.rustdesk.tests.unit.helpers import (
    doc_strings,
    import_name,
    python_files,
)


def _filters():
    """(filter name, function, python relpath) for every exported filter."""
    result = []
    for relpath in python_files("filter"):
        module = importlib.import_module(import_name(relpath))
        for name, func in module.FilterModule().filters().items():
            result.append((name, func, relpath))
    return sorted(result, key=lambda f: f[0])


FILTERS = _filters()
IDS = [f[0] for f in FILTERS]


def _doc_for(name, relpath):
    raw = doc_strings(relpath)
    doc = yaml.safe_load(raw.get("DOCUMENTATION") or "") or {}
    return doc if doc.get("name") == name else None


def test_filters_found():
    assert FILTERS, "no filters found in plugins/filter"


@pytest.mark.parametrize("name, func, relpath", FILTERS, ids=IDS)
def test_filter_is_documented(name, func, relpath):
    doc = _doc_for(name, relpath)
    assert doc, f"filter {name!r} ({relpath}) has no DOCUMENTATION with name: {name}"
    for key in ("short_description", "description", "version_added", "author"):
        assert doc.get(key), f"{name}: {key} missing"
    for key in ("EXAMPLES", "RETURN"):
        assert doc_strings(relpath).get(key), f"{name}: {key} missing"


@pytest.mark.parametrize("name, func, relpath", FILTERS, ids=IDS)
def test_documented_options_match_the_signature(name, func, relpath):
    doc = _doc_for(name, relpath) or {}
    options = dict(doc.get("options") or {})
    assert "_input" in options, f"{name}: _input (the piped value) is not documented"
    options.pop("_input")

    params = list(inspect.signature(func).parameters.values())[1:]  # first one is _input
    by_name = {p.name: p for p in params}

    problems = []
    for pname in sorted(set(by_name) - set(options)):
        problems.append(f"parameter {pname!r} is not documented")
    for oname in sorted(set(options) - set(by_name)):
        problems.append(f"option {oname!r} is documented but not a parameter")
    for pname in sorted(set(by_name) & set(options)):
        has_default = by_name[pname].default is not inspect.Parameter.empty
        required = bool((options[pname] or {}).get("required", False))
        if required == has_default:
            problems.append(f"option {pname!r}: required={required}, but the parameter "
                            f"{'has' if has_default else 'has no'} default")

    positional = doc.get("positional")
    if positional:
        names = [p.strip() for p in str(positional).split(",")]
        if names != [p.name for p in params][:len(names)]:
            problems.append(f"positional {names} does not match the parameter order {[p.name for p in params]}")

    assert not problems, "\n".join(problems)
