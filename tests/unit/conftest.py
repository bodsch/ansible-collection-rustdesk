# -*- coding: utf-8 -*-

# Apache-2.0 (see LICENSE or https://opensource.org/license/apache-2-0)
# SPDX-License-Identifier: Apache-2.0

"""Make sure the tests exercise this checkout, not a copy installed in ~/.ansible/collections."""

from __future__ import annotations

import os

import ansible_collections.bodsch.rustdesk as _collection

_HERE = os.path.realpath(os.path.join(os.path.dirname(__file__), "..", ".."))
_IMPORTED = os.path.realpath(list(_collection.__path__)[0])

if _IMPORTED != _HERE:
    raise RuntimeError(
        f"ansible_collections.bodsch.rustdesk is imported from {_IMPORTED}, not from {_HERE}. "
        "Put the ansible_collections tree that contains this checkout first on PYTHONPATH "
        "(see tests/README.md)."
    )
