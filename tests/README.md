# Tests of `bodsch.rustdesk`

The roles are tested with molecule (`roles/<role>/molecule/`, workflows `rustdesk_server.yml`
and `rustdesk_client.yml`). This directory holds the tests of the Python plugins.

## Layout

```
tests/
├── README.md
├── sanity/
│   ├── ignore-2.17.txt
│   ├── ignore-2.18.txt
│   └── ignore-2.22.txt
└── unit/
    ├── conftest.py
    ├── helpers.py
    └── plugins/
        ├── filter/
        │   └── test_filter_docs.py
        └── modules/
            ├── test_docs_contract.py
            └── test_rustdesk_client_config.py
```

## Unit tests

| file | covers |
| :--- | :---   |
| `unit/plugins/modules/test_docs_contract.py` | `DOCUMENTATION`, `EXAMPLES` and `RETURN` of every module parse as YAML; documented options equal the real `argument_spec` (type, default, required, choices, aliases, elements); check mode support is documented; every return value has `type`, `returned` and `sample`; examples use the FQCN and only existing options |
| `unit/plugins/modules/test_rustdesk_client_config.py` | behaviour of `rustdesk_client_config`: only differing options are set, idempotency, removal with an empty value, `Y` / `N` for booleans, rejected lists / dicts, check mode, diff, failures of the CLI (no root, missing shared library, option that does not stick), password set once / again on change, state file without plaintext and with mode `0600`, clean failure when the state file can not be written, one run through the real `AnsibleModule`. Only `run_command` is faked; `FakeRustDesk` follows the real CLI (errors with rc 0, "Done!" only with a running service) |
| `unit/plugins/filter/test_filter_docs.py` | every filter has `DOCUMENTATION`, `EXAMPLES` and `RETURN`; documented options equal the parameters of the filter function (required exactly when there is no default, `positional` in parameter order) |
| `unit/helpers.py` | shared helpers: reads the doc blocks via `ast`, captures the `argument_spec` by stopping `main()` at the `AnsibleModule` constructor (no module logic runs) |
| `unit/conftest.py` | stops the run if the collection would be imported from another place than this checkout |

The tests need neither root nor RustDesk, they only import the plugins.

## Running

`ansible-test` needs the collection at `.../ansible_collections/bodsch/rustdesk/`:

```sh
ansible-test units --local --python 3.12
ansible-test sanity --local --python 3.12 --skip-test pslint --skip-test shellcheck plugins/ tests/
```

For a quick pytest run from any checkout, link it into a scratch tree first:

```sh
mkdir -p /tmp/ac/ansible_collections/bodsch
ln -sfn "$PWD" /tmp/ac/ansible_collections/bodsch/rustdesk
cd /tmp/ac/ansible_collections/bodsch/rustdesk
PYTHONPATH="/tmp/ac:$HOME/.ansible/collections" python -m pytest tests/unit -q
```

## Sanity ignores

`tests/sanity/ignore-<ansible-core version>.txt`, one file per ansible-core version tested in
`.github/workflows/plugins.yml` (2.17, 2.18 and 2.22 as "latest"). Keep them identical; a new
ansible-core release needs a new file. They only hold rules that apply to modules shipped in
the Ansible community package, not to this collection:

- `validate-modules:missing-gplv3-license`: the collection is Apache-2.0.
- `validate-modules:import-before-documentation`: a style rule of ansible/ansible; the imports
  stay at the top, as in `bodsch.core` (pycodestyle E402 otherwise).

Every other sanity finding is a defect to fix, not to ignore.

## CI

| workflow | runs |
| :---     | :--- |
| `plugins.yml` | `ansible-test sanity` and `ansible-test units` for `plugins/` and `tests/unit/` |
| `rustdesk_server.yml` | molecule scenarios of `rustdesk_server` |
| `rustdesk_client.yml` | molecule scenarios of `rustdesk_client` |
| `linter.yml` | pycodestyle for `plugins/` |
