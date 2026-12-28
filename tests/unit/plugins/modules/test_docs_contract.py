# -*- coding: utf-8 -*-

# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""DOCUMENTATION / EXAMPLES / RETURN must match what each module really accepts and returns.

The argument_spec is taken from the running code (main() up to the AnsibleModule
constructor), not parsed from the source, so it is exactly what Ansible validates.
"""

from __future__ import annotations

import pytest

from ansible.module_utils.parsing.convert_bool import boolean

from ansible_collections.bodsch.rustdesk.tests.unit.helpers import (
    NAMESPACE,
    capture_module_kwargs,
    doc_strings,
    doc_yaml,
    module_names,
)

MODULES = module_names()


def _relpath(name):
    return f"plugins/modules/{name}.py"


def _normalise_default(value, type_):
    if value is None:
        return None
    if type_ == "bool":
        return boolean(value, strict=False)
    if type_ in ("str", "path") and not isinstance(value, str):
        return str(value)
    return value


def _compare_options(doc_options, spec, where=""):
    """Return a list of human-readable differences between documented options and spec."""
    problems = []
    doc_options = doc_options or {}
    spec = spec or {}

    for name in sorted(set(spec) - set(doc_options)):
        problems.append(f"{where}{name}: in argument_spec but not documented")
    for name in sorted(set(doc_options) - set(spec)):
        problems.append(f"{where}{name}: documented but not in argument_spec")

    for name in sorted(set(spec) & set(doc_options)):
        s = spec[name] or {}
        d = doc_options[name] or {}
        here = f"{where}{name}"

        s_type = s.get("type", "str")
        d_type = d.get("type", "str")
        if callable(s_type):
            s_type = d_type  # custom type checker: nothing to compare
        if s_type != d_type:
            problems.append(f"{here}: type spec={s_type!r} doc={d_type!r}")

        for key, empty in (("required", False), ("elements", None)):
            if s.get(key, empty) != d.get(key, empty):
                problems.append(f"{here}: {key} spec={s.get(key, empty)!r} doc={d.get(key, empty)!r}")

        s_default = _normalise_default(s.get("default"), s_type)
        d_default = _normalise_default(d.get("default"), d_type)
        if s_default != d_default:
            problems.append(f"{here}: default spec={s_default!r} doc={d_default!r}")

        s_choices, d_choices = s.get("choices"), d.get("choices")
        if (s_choices is None) != (d_choices is None) or (
            s_choices is not None and sorted(map(str, s_choices)) != sorted(map(str, d_choices))
        ):
            problems.append(f"{here}: choices spec={s_choices!r} doc={d_choices!r}")

        if sorted(s.get("aliases") or []) != sorted(d.get("aliases") or []):
            problems.append(f"{here}: aliases spec={s.get('aliases')!r} doc={d.get('aliases')!r}")

        if s.get("options") or d.get("suboptions"):
            problems.extend(_compare_options(d.get("suboptions"), s.get("options"), here + "."))

    return problems


def test_modules_found():
    assert MODULES, "no modules found in plugins/modules"


@pytest.mark.parametrize("name", MODULES)
def test_doc_blocks_present_and_parse(name):
    raw = doc_strings(_relpath(name))
    for key in ("DOCUMENTATION", "EXAMPLES", "RETURN"):
        assert key in raw, f"{key} missing"
    docs = doc_yaml(_relpath(name))  # raises on invalid YAML
    assert isinstance(docs["DOCUMENTATION"], dict), "DOCUMENTATION is not a mapping"
    assert docs["DOCUMENTATION"].get("module") == name, (
        f"DOCUMENTATION.module is {docs['DOCUMENTATION'].get('module')!r}, expected {name!r}")
    assert isinstance(docs["EXAMPLES"], list), "EXAMPLES is not a list of tasks"
    assert isinstance(docs["RETURN"], dict), "RETURN is not a mapping"


@pytest.mark.parametrize("name", MODULES)
def test_options_match_argument_spec(name):
    doc = doc_yaml(_relpath(name))["DOCUMENTATION"] or {}
    spec = capture_module_kwargs(name).get("argument_spec", {})
    problems = _compare_options(doc.get("options"), spec)
    assert not problems, "\n".join(problems)


@pytest.mark.parametrize("name", MODULES)
def test_check_mode_support_is_documented(name):
    """A module that supports check mode says so in its description or notes."""
    kwargs = capture_module_kwargs(name)
    if not kwargs.get("supports_check_mode"):
        pytest.skip("module does not support check mode")
    doc = doc_yaml(_relpath(name))["DOCUMENTATION"] or {}
    text = " ".join(str(x) for x in (doc.get("description") or []) + (doc.get("notes") or []))
    assert "check mode" in text.lower(), "supports_check_mode=True, but the docs do not mention check mode"


@pytest.mark.parametrize("name", MODULES)
def test_return_values_have_type_and_sample(name):
    returned = doc_yaml(_relpath(name))["RETURN"] or {}
    problems = []
    for key, value in sorted(returned.items()):
        value = value or {}
        for field in ("description", "type", "returned"):
            if field not in value:
                problems.append(f"{key}: {field} missing")
        if value.get("type") == "list" and "elements" not in value:
            problems.append(f"{key}: type list without elements")
        if "sample" not in value:
            problems.append(f"{key}: sample missing")
    assert not problems, "\n".join(problems)


@pytest.mark.parametrize("name", MODULES)
def test_examples_use_fqcn_and_known_options(name):
    spec = capture_module_kwargs(name).get("argument_spec", {})
    known = set(spec)
    for opt in spec.values():
        known.update((opt or {}).get("aliases") or [])

    fqcn = f"{NAMESPACE}.{name}"
    problems = []
    used = False

    for task in doc_yaml(_relpath(name))["EXAMPLES"] or []:
        if not isinstance(task, dict):
            continue
        if name in task:
            problems.append(f"task {task.get('name')!r} uses short name {name!r}, use {fqcn!r}")
        if fqcn not in task and name not in task:
            continue
        used = True
        args = task.get(fqcn, task.get(name))
        if isinstance(args, dict):
            for opt in sorted(set(args) - known):
                problems.append(f"task {task.get('name')!r} uses unknown option {opt!r}")

    if not used:
        problems.append(f"no example task calls {fqcn}")
    assert not problems, "\n".join(problems)
