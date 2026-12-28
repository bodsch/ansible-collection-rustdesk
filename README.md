# Ansible Collection - `bodsch.rustdesk`

A collection of Ansible roles and modules to install and configure a self-hosted
[RustDesk](https://rustdesk.com) environment on Linux.

Everything is installed from the upstream GitHub releases, without Docker.

## Supported platforms

| distribution | version |
| :---         | :---    |
| Arch Linux   | rolling |
| Debian       | 13      |
| Ubuntu       | 24.04   |

Only hosts with systemd. The architectures per role are listed in the role READMEs.

## Requirements

- ansible-core `>= 2.12` (`meta/runtime.yml`); tested in CI with Ansible 13
- the collections (installed automatically with the collection, see `galaxy.yml`):
  - `bodsch.core >= 2.14.2` (`deploy_and_activate`, `facts`, `check_mode`)
  - `bodsch.scm >= 1.14.0` (`scm_release`, resolves the GitHub releases)
  - `community.general >= 10.5` (`pacman`, `dict_kv`)
- `unzip` on the controller for the server archive (see the server role)
- no additional Python libraries on the targets

## Installation

```sh
ansible-galaxy collection install bodsch.rustdesk
```

or in a `requirements.yml`:

```yaml
---
collections:
  - name: bodsch.rustdesk
```

## Roles

| role | description |
| :--- | :---        |
| [`bodsch.rustdesk.rustdesk_server`](./roles/rustdesk_server/README.md) | RustDesk server (`hbbs` ID / rendezvous server, `hbbr` relay server) from the release binaries, as systemd services |
| [`bodsch.rustdesk.rustdesk_client`](./roles/rustdesk_client/README.md) | RustDesk client from the release packages (`.deb` / `.pkg.tar.zst`), configured for a self-hosted server |

## Modules

| module | description |
| :---   | :---        |
| `bodsch.rustdesk.rustdesk_client_config` | idempotent configuration of an installed RustDesk client (options, permanent password) |

## Filters

| filter | description |
| :---   | :---        |
| `bodsch.rustdesk.rustdesk_client_options` | maps `rustdesk_client_server` to RustDesk option names, drops empty values and merges additional options |

```yaml
_rustdesk_client_options: >-
  {{ rustdesk_client_server
     | bodsch.rustdesk.rustdesk_client_options(rustdesk_client_options) }}
```

## Example: server and clients

The server role provides the public key of the server as fact `rustdesk_server_public_key`,
the client role can use it directly:

```yaml
- name: rustdesk server
  hosts: rustdesk_server
  become: true
  roles:
    - role: bodsch.rustdesk.rustdesk_server
      vars:
        rustdesk_server_hbbs:
          relay_servers:
            - rustdesk.example.com:21117

- name: rustdesk clients
  hosts: rustdesk_clients
  become: true
  vars:
    _rustdesk_server: "{{ groups['rustdesk_server'] | first }}"
  roles:
    - role: bodsch.rustdesk.rustdesk_client
      vars:
        rustdesk_client_server:
          id_server: rustdesk.example.com
          relay_server: rustdesk.example.com
          key: "{{ hostvars[_rustdesk_server].rustdesk_server_public_key }}"
```

In a later run without the server play, the key is also available as
`hostvars[<server>].ansible_local.rustdesk_server.public_key` (with fact gathering on the server).

## Testing

Each role has molecule scenarios below `roles/<role>/molecule/`, they run in the GitHub
workflows `rustdesk_server.yml` and `rustdesk_client.yml` on Debian 13 and Ubuntu 24.04
(Arch Linux is currently only tested locally).

The Python plugins have unit and sanity tests below `tests/`, see [tests/README.md](./tests/README.md).

## Links

- https://github.com/rustdesk/rustdesk
- https://github.com/rustdesk/rustdesk-server
- https://rustdesk.com/docs/en/self-host/rustdesk-server-oss/install/

## Author

- Bodo Schulz

## License

Copyright (c) 2026, Bodo Schulz

Apache License 2.0
