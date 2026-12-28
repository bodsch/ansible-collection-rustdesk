# Ansible Role: `bodsch.rustdesk.rustdesk_client`

Installs the [RustDesk](https://github.com/rustdesk/rustdesk) client from the upstream GitHub release
and configures it for a self-hosted RustDesk server.

No Docker, Flatpak or AppImage is used: the role installs the native package of the release
(`.deb` on Debian / Ubuntu, `.pkg.tar.zst` on Arch Linux). The distribution package manager
resolves the dependencies, the package ships the `rustdesk` systemd service.

The configuration is done with the `bodsch.rustdesk.rustdesk_client_config` module, which uses
`rustdesk --option` and `rustdesk --password` (the same mechanism as the official deployment
scripts) and only changes values that differ.

## Requirements

- the collections `bodsch.core`, `bodsch.scm` and `community.general`

```sh
ansible-galaxy collection install bodsch.core bodsch.scm community.general
```

### Supported platforms

| distribution | version | architectures         |
| :---         | :---    | :---                  |
| Arch Linux   | rolling | `x86_64`              |
| Debian       | 13      | `x86_64`, `aarch64`   |
| Ubuntu       | 24.04   | `x86_64`, `aarch64`   |

Only hosts with systemd. RustDesk does not publish Arch packages for `aarch64`.

## Role Variables

```yaml
# version to install, or "latest"
rustdesk_client_version: "1.5.5"

rustdesk_client_release:
  provider: github
  host: https://github.com
  project: rustdesk
  repository: rustdesk
  # regular expression to select the package from the release assets.
  # empty: use the default for the distribution
  #   Debian / Ubuntu: rustdesk-<version>-<arch>.deb
  #   Arch Linux     : rustdesk-<version>-<pkgrel>-<arch>.pkg.tar.zst
  asset_regex: ""

# download the package directly on the target host instead of on the controller
rustdesk_client_direct_download: false

# self-hosted RustDesk server.
# empty values are left untouched (RustDesk then uses its public servers).
rustdesk_client_server:
  # ID / rendezvous server: host[:port] (default port 21116)
  id_server: ""
  # relay server: host[:port] (default port 21117)
  relay_server: ""
  # API server (only for RustDesk Server Pro), e.g. https://rustdesk.example.com
  api_server: ""
  # public key of the server (content of id_ed25519.pub)
  key: ""

# further RustDesk options (see `rustdesk --option <name>`),
# an empty value removes the option, booleans are written as "Y" / "N".
rustdesk_client_options: {}
#  verification-method: use-permanent-password
#  approve-mode: password
#  direct-server: "Y"

# permanent password for unattended access. empty: don't touch the password.
rustdesk_client_password: ""

rustdesk_client_service:
  state: started
  enabled: true
```

`rustdesk_client_release`, `rustdesk_client_server` and `rustdesk_client_service` are merged
recursively with the defaults, so it is enough to set the keys that differ.

### Server and options

| variable | description |
| :---     | :---        |
| `rustdesk_client_server` | self-hosted server. Is mapped to the RustDesk options `custom-rendezvous-server`, `relay-server`, `api-server` and `key`. Empty values are not touched. |
| `rustdesk_client_options` | further RustDesk options (`rustdesk --option <name> <value>`). An empty value removes the option, booleans are written as `Y` / `N`. Overrides values from `rustdesk_client_server`. |
| `rustdesk_client_password` | permanent password for unattended access. Empty: the password is not touched. |

The mapping is done by the filter
[`bodsch.rustdesk.rustdesk_client_options`](../../README.md#filters):

| `rustdesk_client_server` | RustDesk option            |
| :---                     | :---                       |
| `id_server`              | `custom-rendezvous-server` |
| `relay_server`           | `relay-server`             |
| `api_server`             | `api-server`               |
| `key`                    | `key`                      |

Unknown keys in `rustdesk_client_server` are ignored with a warning.

### Permanent password

RustDesk can not report the current password. The module therefore stores a salted PBKDF2
hash of the last password it has set in `/var/lib/rustdesk-client/permanent_password` (mode `0600`)
and only sets the password again if it differs.

Setting the password needs the RustDesk service to answer on its IPC socket, which is
normally the case on hosts with a graphical session (or a display manager).
Use `no_log` / ansible-vault for the password.

### Download

The package is downloaded to the controller (`~/.cache/ansible/rustdesk-client/<version>`, or
`$CUSTOM_LOCAL_TMP_DIRECTORY`) and copied to `/var/cache/ansible/rustdesk-client` on the host.
With `rustdesk_client_direct_download: true` every host downloads it itself into that directory.

Download and installation only happen when the installed package version differs from
`rustdesk_client_version`.

GitHub API rate limits can be avoided with the environment variables `GH_USER` and `GH_TOKEN`
(`FJ_USER` / `FJ_TOKEN` when `rustdesk_client_release.provider` is `forgejo`).

## Example Playbook

```yaml
- hosts: rustdesk_clients
  become: true
  roles:
    - role: bodsch.rustdesk.rustdesk_client
      vars:
        rustdesk_client_server:
          id_server: rustdesk.example.com
          relay_server: rustdesk.example.com
          key: "{{ hostvars['rustdesk.example.com'].rustdesk_server_public_key }}"
```

Unattended access with a permanent password:

```yaml
- hosts: rustdesk_clients
  become: true
  roles:
    - role: bodsch.rustdesk.rustdesk_client
      vars:
        rustdesk_client_server:
          id_server: rustdesk.example.com
          relay_server: rustdesk.example.com
          key: "{{ hostvars['rustdesk.example.com'].rustdesk_server_public_key }}"
        rustdesk_client_options:
          verification-method: use-permanent-password
        rustdesk_client_password: "{{ vault_rustdesk_password }}"
```

## Behaviour / Notes

| path | content |
| :--- | :---    |
| `/var/cache/ansible/rustdesk-client/` | downloaded package |
| `/var/lib/rustdesk-client/permanent_password` | salted hash of the last set password (mode `0600`) |
| `/etc/ansible/facts.d/rustdesk_client.fact` | local fact: `version` |

- A new package or changed options restart the `rustdesk` service.
- On Debian / Ubuntu the apt cache is refreshed (at most once per hour) before the package is installed.
- On Arch Linux the role installs `desktop-file-utils` and `libpulse` first. The upstream package
  does not declare `libpulse`, without it the RustDesk service does not start and
  `rustdesk --option` silently does nothing; the module detects this and fails.
- In check mode the role only validates the configuration: it does not download, install,
  configure or restart anything.
- The RustDesk ID of the host is printed at the end of the run.

## Links

- [RustDesk](https://github.com/rustdesk/rustdesk)
- [RustDesk client deployment](https://rustdesk.com/docs/en/self-host/client-deployment/)

## Author

- Bodo Schulz

## License

[Apache](LICENSE)
