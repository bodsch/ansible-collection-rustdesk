# -*- coding: utf-8 -*-

# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""Shared helpers for the unit tests of bodsch.rustdesk."""

from __future__ import annotations

import ast
import importlib
import os

import yaml

COLLECTION_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PLUGINS = os.path.join(COLLECTION_ROOT, "plugins")
NAMESPACE = "bodsch.rustdesk"
PACKAGE = "ansible_collections.bodsch.rustdesk.plugins"

DOC_BLOCKS = ("DOCUMENTATION", "EXAMPLES", "RETURN")


def python_files(subdir):
    """Relative paths (from the collection root) of the plugin files in plugins/<subdir>."""
    directory = os.path.join(PLUGINS, subdir)
    if not os.path.isdir(directory):
        return []
    return sorted(
        os.path.join("plugins", subdir, name)
        for name in os.listdir(directory)
        if name.endswith(".py") and not name.startswith("_")
    )


def module_names():
    """Names of all modules in plugins/modules."""
    return [os.path.splitext(os.path.basename(p))[0] for p in python_files("modules")]


def import_name(relpath):
    """Python import path of a plugin file, e.g. plugins/filter/x.py -> ...plugins.filter.x."""
    parts = os.path.splitext(relpath)[0].split(os.sep)
    return "ansible_collections.bodsch.rustdesk." + ".".join(parts)


def doc_strings(relpath):
    """Return {DOCUMENTATION, EXAMPLES, RETURN} as raw strings, read via ast (no import)."""
    with open(os.path.join(COLLECTION_ROOT, relpath), encoding="utf-8") as fh:
        tree = ast.parse(fh.read(), filename=relpath)
    result = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            name = node.targets[0].id
            if name in DOC_BLOCKS and isinstance(node.value, ast.Constant):
                result[name] = node.value.value
    return result


def doc_yaml(relpath):
    """Parse DOCUMENTATION/EXAMPLES/RETURN as YAML. Missing blocks are None."""
    raw = doc_strings(relpath)
    return {key: (yaml.safe_load(raw[key]) if raw.get(key) is not None else None) for key in DOC_BLOCKS}


class _ArgSpecCaptured(Exception):
    def __init__(self, kwargs):
        super().__init__("argument_spec captured")
        self.kwargs = kwargs


def capture_module_kwargs(module_name):
    """Import plugins/modules/<module_name> and return the kwargs main() passes to AnsibleModule.

    AnsibleModule.__init__ is replaced for the duration of the call, so main() stops at
    the constructor; nothing of the module's logic runs.
    """
    from ansible.module_utils import basic

    mod = importlib.import_module(f"{PACKAGE}.modules.{module_name}")

    def fake_init(self, *args, **kwargs):
        if args:
            kwargs = dict(kwargs, argument_spec=args[0])
        raise _ArgSpecCaptured(kwargs)

    original = basic.AnsibleModule.__init__
    basic.AnsibleModule.__init__ = fake_init
    try:
        mod.main()
    except _ArgSpecCaptured as captured:
        return captured.kwargs
    finally:
        basic.AnsibleModule.__init__ = original
    raise AssertionError(f"{module_name}: main() returned without creating an AnsibleModule")
