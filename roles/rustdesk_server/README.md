# Ansible Role: `bodsch.rustdesk.rustdesk_server`

Installs and configures the open source [RustDesk server](https://github.com/rustdesk/rustdesk-server)
(`hbbs`: ID / rendezvous server, `hbbr`: relay server) from the upstream release archives.

No Docker and no distribution packages are used: the binaries are downloaded from GitHub,
installed into a versioned directory (`/usr/local/opt/rustdesk-server/<version>`), linked to
`/usr/bin` and run as systemd services under an unprivileged system user.

## Requirements

- the collections `bodsch.core`, `bodsch.scm` and `community.general`
- `unzip` on the controller (or on the target with `rustdesk_server_direct_download: true`).
  The role installs `unzip` on the target itself, not on the controller.

```sh
ansible-galaxy collection install bodsch.core bodsch.scm community.general
```

### Supported platforms

| distribution | version |
| :---         | :---    |
| Arch Linux   | rolling |
| Debian       | 13      |
| Ubuntu       | 24.04   |

Only hosts with systemd. Architectures: `x86_64`, `aarch64`, `armv7l`, `i386`/`i686`.

## Role Variables

```yaml
# version to install, or "latest"
rustdesk_server_version: "1.1.16"

rustdesk_server_release:
  provider: github
  host: https://github.com
  project: rustdesk
  repository: rustdesk-server
  # placeholders: {version}, {tag}, {system} (lowercase), {arch}
  asset: "rustdesk-server-{system}-{arch}.zip"
  binaries:
    - hbbs
    - hbbr
    - rustdesk-utils

# download the archive directly on the target host instead of on the controller
rustdesk_server_direct_download: false

rustdesk_server_system_user:
  owner: rustdesk
  group: rustdesk

# working directory of hbbs/hbbr: holds the keypair (id_ed25519, id_ed25519.pub)
# and the peer database (db_v2.sqlite3)
rustdesk_server_data_directory: /var/lib/rustdesk-server

# optional pre-generated keypair (base64, as written by hbbs).
# when empty, hbbs creates a new keypair on its first start.
rustdesk_server_keys:
  private: ""
  public: ""

# ID / rendezvous server
rustdesk_server_hbbs:
  enabled: true
  # main port (tcp+udp). hbbs also listens on port-1 (tcp, NAT test)
  # and port+2 (tcp, websocket).
  port: 21116
  # "_"      : use (or create) the keypair in the data directory and only allow
  #            clients with the matching public key (recommended)
  # <string> : a fixed key
  # ""       : option is omitted, hbbs then uses its built-in default ("-"),
  #            which also creates and enforces the keypair
  key: "_"
  # default relay servers handed to the clients (host[:port])
  relay_servers: []
  # additional rendezvous servers
  rendezvous_servers: []
  # LAN detection, e.g. 192.168.0.0/16
  mask: ""
  # UDP receive buffer size (set net.core.rmem_max first)
  rmem: ""
  serial: ""
  software_url: ""
  # force all connections through the relay server
  always_use_relay: false
  log_level: info
  # additional environment variables for the service
  environment: {}

# relay server
rustdesk_server_hbbr:
  enabled: true
  # main port (tcp). hbbr also listens on port+2 (tcp, websocket).
  port: 21117
  # "_"      : use the keypair created by hbbs in the data directory and only
  #            allow clients with the matching public key (recommended)
  # <string> : a fixed key
  # ""       : no key enforcement on the relay (not recommended)
  key: "_"
  log_level: info
  environment: {}

rustdesk_server_service:
  state: started
  enabled: true
```

Every dictionary (`rustdesk_server_system_user`, `rustdesk_server_keys`, `rustdesk_server_hbbs`,
`rustdesk_server_hbbr`, `rustdesk_server_service`, `rustdesk_server_release`) is merged
recursively with the defaults, so it is enough to set the keys that differ.

### `rustdesk_server_hbbs`

| parameter            | default  | description |
| :---                 | :---     | :---        |
| `enabled`            | `true`   | run the `rustdesk-hbbs` service |
| `port`               | `21116`  | listening port (see [ports](#network-ports)) |
| `key`                | `_`      | `_`: use / create the keypair and enforce it. any other string: fixed key. empty: built-in default (also creates and enforces the keypair) |
| `relay_servers`      | `[]`     | relay servers handed to the clients, `host[:port]` |
| `rendezvous_servers` | `[]`     | additional rendezvous servers |
| `mask`               | `""`     | LAN network, e.g. `192.168.0.0/16` |
| `rmem`               | `""`     | UDP receive buffer size (set `net.core.rmem_max` first) |
| `serial`             | `""`     | configuration update serial number |
| `software_url`       | `""`     | download URL of the newest RustDesk client |
| `always_use_relay`   | `false`  | force all connections through the relay (`ALWAYS_USE_RELAY=Y`) |
| `log_level`          | `info`   | `RUST_LOG` |
| `environment`        | `{}`     | further environment variables |

### `rustdesk_server_hbbr`

| parameter     | default | description |
| :---          | :---    | :---        |
| `enabled`     | `true`  | run the `rustdesk-hbbr` service |
| `port`        | `21117` | listening port |
| `key`         | `_`     | `_`: enforce the keypair created by hbbs. any other string: fixed key. empty: no key enforcement |
| `log_level`   | `info`  | `RUST_LOG` |
| `environment` | `{}`    | further environment variables |

### `rustdesk_server_keys`

Either both `private` and `public` or none of them must be set, otherwise the role fails.
See [key handling](#key-handling).

### Download

The archive is downloaded once to the controller
(`~/.cache/ansible/rustdesk-server/<version>`, or `$CUSTOM_LOCAL_TMP_DIRECTORY`) and copied to the
hosts. With `rustdesk_server_direct_download: true` every host downloads it itself.

With `rustdesk_server_direct_download: true` the archive is stored on the target in
`/var/cache/ansible/rustdesk-server/<version>` (or `$CUSTOM_LOCAL_TMP_DIRECTORY`).

GitHub API rate limits can be avoided with the environment variables `GH_USER` and `GH_TOKEN`
(`FJ_USER` / `FJ_TOKEN` when `rustdesk_server_release.provider` is `forgejo`).

## Example Playbook

```yaml
- hosts: rustdesk_server
  become: true
  roles:
    - role: bodsch.rustdesk.rustdesk_server
      vars:
        rustdesk_server_hbbs:
          relay_servers:
            - rustdesk.example.com:21117
```

With a fixed keypair from ansible-vault and the relay forced for all connections:

```yaml
- hosts: rustdesk_server
  become: true
  roles:
    - role: bodsch.rustdesk.rustdesk_server
      vars:
        rustdesk_server_keys:
          private: "{{ vault_rustdesk_server_private_key }}"
          public: "{{ vault_rustdesk_server_public_key }}"
        rustdesk_server_hbbs:
          relay_servers:
            - rustdesk.example.com:21117
          always_use_relay: true
```

## Behaviour / Notes

### Key handling

On its first start `hbbs` creates a keypair (`id_ed25519` / `id_ed25519.pub`) in
`rustdesk_server_data_directory`. With `key: "_"` (default) `hbbs` and `hbbr` only accept
clients that know the public key.

The role reads the public key after the services are started and provides it as

- the fact `rustdesk_server_public_key`
- the local fact `ansible_local.rustdesk_server.public_key`

so it can be handed to the client role (see the collection README).

To keep the same key across re-installations, put an existing keypair (e.g. from ansible-vault)
into `rustdesk_server_keys`.

### Network ports

Open these ports in your firewall (the role does not manage a firewall):

| service | port         | protocol | purpose                     |
| :---    | :---         | :---     | :---                        |
| hbbs    | `port - 1`   | tcp      | NAT type test (21115)       |
| hbbs    | `port`       | tcp+udp  | ID registration / hole punching (21116) |
| hbbs    | `port + 2`   | tcp      | websocket, web client (21118) |
| hbbr    | `port`       | tcp      | relay (21117)               |
| hbbr    | `port + 2`   | tcp      | websocket, web client (21119) |

The websocket ports (`port + 2`) are only needed for the RustDesk web client. Without it,
keep them closed.

### Reverse proxy and TLS

No proxy is needed in front of `hbbs` and `hbbr`, and the main ports should not be proxied:

- `hbbs` and `hbbr` use their own protocol over TCP and UDP, not HTTP. A TLS terminating
  reverse proxy can not handle it.
- The traffic is protected by RustDesk itself: the clients verify the server with its public
  key (keep `key: "_"` and hand `rustdesk_server_public_key` to the clients), and the session
  between two clients is end-to-end encrypted, also when it runs through `hbbr`.
- `hbbs` has to see the real public address of the clients for NAT traversal (hole punching).
  Behind a TCP / UDP proxy (e.g. nginx `stream`, HAProxy in TCP mode) every connection falls
  back to the relay or fails. UDP on `port` must reach `hbbs` directly.

The only exception is the **web client**: when it is served over HTTPS, the browser needs
`wss://`. Put a reverse proxy that terminates TLS in front of the websocket ports only
(`hbbs` 21118, `hbbr` 21119) and keep the other ports directly reachable.

The role does not install a proxy or certificates; use your nginx role for that. Example
`location` blocks for the HTTPS `server` of `rustdesk.example.com`, with nginx on the same
host as `hbbs` / `hbbr` (the paths `/ws/id` and `/ws/relay` are the ones the RustDesk web
client uses):

```nginx
# websocket of hbbs (ID / rendezvous server)
location /ws/id {
    proxy_pass         http://127.0.0.1:21118;
    proxy_http_version 1.1;
    proxy_set_header   Upgrade $http_upgrade;
    proxy_set_header   Connection "upgrade";
    proxy_set_header   Host $host;
    proxy_set_header   X-Real-IP $remote_addr;
    proxy_set_header   X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_read_timeout 120s;
}

# websocket of hbbr (relay server)
location /ws/relay {
    proxy_pass         http://127.0.0.1:21119;
    proxy_http_version 1.1;
    proxy_set_header   Upgrade $http_upgrade;
    proxy_set_header   Connection "upgrade";
    proxy_set_header   Host $host;
    proxy_set_header   X-Real-IP $remote_addr;
    proxy_set_header   X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_read_timeout 120s;
}
```

With this proxy the ports 21118 and 21119 only need to be reachable from nginx, not from the
internet. Whether a web client can be used with the open source server at all depends on
the RustDesk web client (the self-hosted web client is part of RustDesk Server Pro); check
the current RustDesk documentation first. This setup is not covered by the molecule tests.

### Files and services

| path | content |
| :--- | :---    |
| `/usr/local/opt/rustdesk-server/<version>/` | `hbbs`, `hbbr`, `rustdesk-utils`, linked to `/usr/bin` |
| `/etc/default/rustdesk-hbbs`, `/etc/default/rustdesk-hbbr` | `RUST_LOG`, environment, command line (`OPTIONS`) |
| `/lib/systemd/system/rustdesk-hbbs.service`, `rustdesk-hbbr.service` | systemd units (hardened, `ProtectSystem=strict`, only the data directory is writable) |
| `rustdesk_server_data_directory` | keypair and peer database, owned by the system user, mode `0750` |
| `/etc/ansible/facts.d/rustdesk_server.fact` | local fact: `version`, `public_key`, `hbbs_port`, `hbbr_port` |

- New binaries, a changed run configuration or a new keypair restart the affected services.
- `hbbs` is always started before `hbbr`.
- With `enabled: false` the service is stopped and disabled, the binaries stay installed.
- In check mode the role only validates the configuration, it does not download, install or
  change anything.
- The release is resolved and downloaded once per play (`run_once`). Hosts with different CPU
  architectures in the same play therefore all get the binaries of the first host; run the
  role separately per architecture.

## Links

- [rustdesk-server](https://github.com/rustdesk/rustdesk-server)
- [RustDesk self-host documentation](https://rustdesk.com/docs/en/self-host/rustdesk-server-oss/install/)

## Author

- Bodo Schulz

## License

[Apache](LICENSE)
