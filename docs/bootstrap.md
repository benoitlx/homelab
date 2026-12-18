# Bootstrap: deploying from zero

All secrets in this repo are read from a self-hosted **Vaultwarden** vault via
`lookup('pipe', 'rbw get ...')` (see [secrets.md](secrets.md)).
That creates a circular dependency the very first time you deploy: Vaultwarden
itself is deployed by the same playbooks, so it can't be up yet when its own
secrets are looked up. There is no Bitwarden cloud fallback in this setup.
The sequence below breaks the cycle with a small local, gitignored file
instead.

## Before anything is deployed

```bash
cp bootstrap-secrets.yml.example .bootstrap-secrets.yml
```

Fill in the values that don't depend on any infra existing yet:

- `caddy_ovh_application_key` / `caddy_ovh_application_secret` / `caddy_ovh_consumer_key`: from the [OVH API token page](https://api.ovh.com/createToken/)
- `headplane_cookie_secret`: any random 32-char string

Leave `headscale_api_key` empty for now because it doesn't exist yet.

Also leave `vaultwarden_client_id` / `vaultwarden_client_secret` empty — they
depend on Zitadel, which isn't deployed yet either. Vaultwarden deploys with
SSO disabled while they're empty, and enables it once you fill in real values.

## Bootstrap the control-server

```bash
just bootstrap-control-server
```

This deploys `common`, `headscale`, `caddy`, and `fail2ban` on the control-server,
skipping the two roles (`artis3n.tailscale.machine`, `headplane`) that need
secrets Headscale hasn't generated yet. `caddy` resolves its OVH keys from
`.bootstrap-secrets.yml` instead of Vaultwarden.

Once it's done, SSH into the control-server and generate the Headscale-backed secret:

```bash
sudo headscale users create ansible-managed
sudo headscale apikeys create
```

Add the value to `.bootstrap-secrets.yml`:

```yaml
headscale_api_key: "<api key output above>"
```

Every Tailscale node identity from here on (the control-server's own client,
every other host's client, every compose service's sidecar) gets a
single-use pre-auth key minted on demand from this API key, so no other
Tailscale secret needs to exist anywhere.

## Deploy Vaultwarden only

```bash
just bootstrap-vaultwarden
```

This installs Docker, joins `pi4` to the tailnet, and deploys **only** the
`vault` compose service (via `-e compose_up_only=vault`). Both the host's own
tailnet join and the `vault` sidecar's join mint their pre-auth key from
`headscale_api_key`, still read from `.bootstrap-secrets.yml` since
Vaultwarden doesn't exist until this step finishes.

## Move secrets into Vaultwarden

Open the Vaultwarden instance you just deployed, create the `ansible`
vault/collection, and add every item listed in [secrets.md](secrets.md),
using the values currently sitting in `.bootstrap-secrets.yml`.

Then point the local [`rbw`](https://github.com/doy/rbw) CLI at it and log in:

```bash
rbw config set base_url https://vault.<your-domain>
rbw config set email <your-vaultwarden-email>
rbw login
rbw sync
```

Once every item is confirmed present in Vaultwarden, delete the temp file:

```bash
rm .bootstrap-secrets.yml
```

## Deploy everything else

```bash
just playbook-deploy-control-server
just playbook-deploy-services
```

No flags, no extra-vars, every `rbw` lookup now resolves against Vaultwarden,
including the rest of `pi4`'s services and every other host. This is what
deploys Zitadel.

## Log into Zitadel (once it's deployed)

Visit `https://<zitadel_domain>` and sign in with `zitadel_admin_email` /
`zitadel_admin_password` (see [secrets.md](secrets.md)) — Zitadel forces a
password change on this first login.

All the applications below use the authentication method **CODE**, so that
Zitadel issues a client secret. Don't pick Zitadel's **PKCE** method: it
doesn't issue one. The clients still use PKCE on top of their secret, this is
enabled on their side.

Zitadel is reachable from the internet, so before enabling any SSO, disable
self-registration in its console (login settings of the instance and of your
organization), and create accounts yourself.

## Enable Vaultwarden SSO (optional, once Zitadel is up)

In Zitadel's console, create a project and an OIDC application named
"Vaultwarden" (type Web, authentication method **CODE**) with redirect URI
`https://<vaultwarden service name>.<your-domain>/identity/connect/oidc-signin`
(e.g. `https://vault.<your-domain>/...`), then add
its client id/secret as `vaultwarden_client_id` / `vaultwarden_client_secret`
items in Vaultwarden's own vault (see [secrets.md](secrets.md)). Redeploy
Vaultwarden to pick them up:

```bash
just playbook-deploy-services --limit pi4 -e compose_up_only=vault
```

## Enable Headscale and Headplane SSO (optional, once Zitadel is up)

Headscale and Headplane share **one** OIDC application: Headplane matches its
users with Headscale's through the ID the identity provider gives them, which
must therefore come from the same client (see
[Headplane's SSO docs](https://headplane.net/features/sso)).

In Zitadel's console, create an OIDC application named "Headscale" (type Web,
authentication method **CODE**, "Use new Login UI" unchecked) with both
redirect URIs:

- `https://headscale.<your-domain>/oidc/callback`
- `https://headplane.<your-domain>/admin/oidc/callback`

Then, in `inventory/group_vars/control_server.yml`:

- add its client id/secret as `headscale_client_id` / `headscale_client_secret`
  (Headplane reuses them, see `roles/headplane/defaults/main.yml`);
- set `idp_up: true`, which enables OIDC for both;
- list who can register machines: the roles of the Tailnet project in
  `headscale_oidc_allowed_groups` (see [zitadel.md](zitadel.md)), or emails
  in `headscale_oidc_allowed_users` (the playbook refuses to enable OIDC
  without one of them).

Redeploy the control-server:

```bash
just playbook-deploy-control-server
```

To check that a new user can join the tailnet, register a throwaway node from
a container (`--network=host` because rootless podman may have no outbound
network otherwise, `--port=0` to avoid clashing with the host's tailscaled):

```bash
podman run --rm -it --network=host docker.io/tailscale/tailscale:latest sh -c '
  tailscaled --tun=userspace-networking --state=mem: --port=0 --socket=/tmp/ts.sock >/dev/null 2>&1 &
  sleep 3
  tailscale --socket=/tmp/ts.sock up --login-server=https://headscale.<your-domain> --hostname=ts-test
  sh'
```

Open the printed URL in a private window and sign in with an allowed account,
then try again with an account that isn't in the list: Headscale must refuse
it. Afterwards, remove the node with
`sudo headscale nodes delete --identifier <id>` (see
`sudo headscale nodes list`).

## Dashboard (Glance)

`dash` runs [Glance](https://github.com/glanceapp/glance), reachable on the
tailnet only and without login. Its page isn't edited by hand: the deployment
generates it from the inventory, with one tile per web service of every host
(and every `caddy_host_sites` entry), showing whether it's up.

```yaml
  - name: dash
    file: glance
    public: false
    tags:
      - semi-private
```

Titles and icons of known apps come from `compose_up_glance_apps`
(`roles/compose_up/defaults/main.yml`). Per service, `dashboard_title` and
`dashboard_icon` override them and `dashboard: false` hides the tile. Links
outside the inventory go in `compose_up_glance_extra_sites`. A new service
shows up on the next deployment of the dashboard's host:

```bash
just playbook-deploy-services --limit pi4 -e compose_up_only=dash
```

## Set up Forgejo (optional)

Forgejo is a private Git forge, reachable on the tailnet only. Declare it in
`inventory/host_vars/<host>.yml`:

```yaml
  - name: git
    file: forgejo
    public: false
    tags:
      - semi-private
```

Create the `forgejo_secret_key` item (see [secrets.md](secrets.md)), then
deploy:

```bash
just playbook-deploy-services --limit pi4 -e compose_up_only=git
```

As for the other private services, add a DNS A record `git.<your-domain>`
pointing to the node's tailnet IP (`sudo headscale nodes list` on the VPS).
Then create the admin account on the host; the command prints a password that
must be changed at first login:

```bash
docker exec -u git forgejo forgejo admin user create --admin \
  --username <you> --email <your email> --random-password
```

To sign in with Zitadel, create an OIDC application named "Forgejo" (type Web,
authentication method **CODE**), redirect URI
`https://git.<your-domain>/user/oauth2/Zitadel/callback`. Add its client
id/secret as `forgejo_client_id` / `forgejo_client_secret` (see
[secrets.md](secrets.md)) and redeploy: the deployment creates Forgejo's
`Zitadel` authentication source, and keeps it up to date afterwards. Don't
rename it in Forgejo, the name is part of the redirect URI. Accounts can then
only be created by signing in with Zitadel. To use your admin account with
Zitadel, sign in with Zitadel and choose to link it to the existing account.

Git over SSH goes straight to the service's tailnet node:
`git clone git@git.<your-domain>:<user>/<repo>.git`. Repositories, the
database and the SSH host keys are all in `/home/ansible/forgejo/config`.

### Actions runner (optional)

The `forgejo_runner` role installs `forgejo-runner` as a systemd service, under
its own `forgejo-runner` user, and declares it to Forgejo: no registration
token to copy. Create the `forgejo_runner_secret` item (see
[secrets.md](secrets.md)), then enable it in the host's
`inventory/host_vars/<host>.yml`:

```yaml
forgejo_runner_enabled: true
# Only your repositories can use it. Leave it out for an instance-wide runner
forgejo_runner_scope: <your Forgejo user>
forgejo_runner_labels:
  # runs-on: pi -> the job runs directly on the host, as forgejo-runner
  - pi:host
  # runs-on: docker -> the job runs in a container
  - docker:docker://node:22-bookworm
# Optional tools for host-mode jobs, in forgejo-runner's ~/.cargo/bin
forgejo_runner_rust: true
forgejo_runner_rust_targets: [wasm32-unknown-unknown]
forgejo_runner_trunk: true
```

The runner must run on the host where Forgejo runs, or set
`forgejo_runner_forgejo_host` to that host. Host-mode jobs run any code the
workflow asks for with `forgejo-runner`'s rights, and a `docker://` label adds
`forgejo-runner` to the `docker` group, which amounts to root on the host:
keep `forgejo_runner_scope` set to an owner you trust. Then deploy, and check
that the runner is online in Forgejo, under your user's Settings → Actions →
Runners:

```bash
just playbook-deploy-services --limit pi4
```

Actions are on by default; a repository only needs a workflow in
`.forgejo/workflows/`. `rustup update` isn't run by the deployment.

### vocab (optional)

vocab's sync server runs on the host, not in a container: its own CI
(`deploy/deploy.sh`, on the `pi:host` runner above) builds it and installs it
in `/opt/vocab`. The `vocab` role prepares the rest: that directory, owned by
the runner's user, `/etc/vocab-server.env` with the token, the
`vocab-server` systemd unit, and a sudoers rule that only allows
`systemctl restart vocab-server`. The service listens on port 8787 on every
address, but systemd only accepts localhost and the tailnet.

Create the `vocab_sync_token` item (see [secrets.md](secrets.md)), then in
`inventory/host_vars/<host>.yml`:

```yaml
vocab_enabled: true
vocab_port: 8787
vocab_sync_token: "{{ lookup('pipe', 'rbw get --field notes vocab_sync_token') }}"
# Proxied by the VPS's Caddy to <host>.<headscale_base_domain>:8787
caddy_host_sites:
  - name: vocab
    port: "{{ vocab_port }}"
    tailnet_only: true
```

A `caddy_host_sites` entry is tailnet only by default. To also let a few
public addresses in (the DNS record then points to the VPS's public IP), list
them in `allowed_ips`: everything else is still dropped. Glance's check then
comes from the home's public IP and is refused too: hide the entry from the
dashboard with `dashboard: false`.

Deploy both playbooks, and add a DNS A record `vocab.<your-domain>` pointing
to the VPS's tailnet IP (like Headplane's):

```bash
just playbook-deploy-services --limit pi4
just playbook-deploy-control-server
```

Until the first CI run installs the binary, the service stays stopped without
failing. Then push to vocab's `main`, or use "Run workflow" in its Actions tab.
The database is `/var/lib/vocab-server/vocab.db`: that's the file to back up.

## Monitoring (optional)

Prometheus, Loki, Alertmanager and Grafana run on the VPS, outside the home:
an outage of the house, pi4 or the NAS still raises an alert. They share one
tailnet node, `monitor`; the hosts' Grafana Alloy agents push their metrics
and logs to it, and Grafana is reachable on the tailnet only. Declare it in
`inventory/host_vars/vps.yml`:

```yaml
services:
  - name: monitor
    file: monitoring
    public: false
    tags:
      - semi-private
```

Create the `grafana_admin_password` item and, for the alerts,
`alertmanager_discord_webhook` (see [secrets.md](secrets.md)), then deploy the
control server:

```bash
just playbook-deploy-control-server
```

As for the other private services, add a DNS A record `monitor.<your-domain>`
pointing to the node's tailnet IP (`sudo headscale nodes list` on the VPS).

The stack is kept to one of the VPS's CPUs (`compose_up_monitoring_cpuset`)
and to 30 days of history (`compose_up_monitoring_retention`, plus an 8 GB cap
for Prometheus). Dashboards are files deployed by Ansible, in
`config/grafana/dashboards`; a dashboard made in the UI is stored in Grafana's
database, which is backed up.

To sign in with Zitadel, create a project "Monitoring" with the roles
`monitoring-admin` and `monitoring-viewer` (see [zitadel.md](zitadel.md)), and
an OIDC application named "Grafana" in it (type Web, authentication method
**CODE**), redirect URI `https://monitor.<your-domain>/login/generic_oauth`,
post-logout URI `https://monitor.<your-domain>/login`. Add its client
id/secret as `grafana_client_id` / `grafana_client_secret` and redeploy. A
user without one of the two roles can't get in; the local `admin` account
keeps working.

### Synology NAS: disks, RAID and logs

DSM exposes the health of the disks (SMART, bad sectors, temperatures), of the
RAID and of the fans over SNMP. The stack's snmp_exporter queries it over the
tailnet, with SNMP v3 (authenticated and encrypted):

1. In DSM, Control Panel → Terminal & SNMP → SNMP: enable SNMP, uncheck
   SNMPv1/v2c, check **SNMPv3** with a user name, the protocol **SHA** and its
   password, and privacy **AES** with its password. The firewall must let the
   tailnet reach UDP port 161 (it already allows 100.64.0.0/10).
2. Store the same three values as `nas_snmp_username`,
   `nas_snmp_auth_password` and `nas_snmp_priv_password`, and list the NAS in
   `compose_up_monitoring_snmp_targets` (`host_vars/vps.yml`):

   ```yaml
   compose_up_monitoring_snmp_targets:
     - name: nas
       address: "nas.{{ headscale_base_domain }}"
   ```

   The `monitor` service also needs `reaches: ["nas:161"]` in the ACL.

DSM's own logs (logins, disks, Hyper Backup) don't go to journald: send them
to the NAS's Alloy agent. Set `compose_up_alloy_syslog_listen:
"127.0.0.1:1514"` in `host_vars/nas.yml`, redeploy Alloy on the NAS, then in
DSM: Log Center → Log Sending, server `127.0.0.1`, port `1514`, protocol
**TCP**, format **IETF (RFC 5424)**. In Grafana, they're under
`{host="nas", job="syslog"}`.

Hyper Backup writes the result of each task's last run in
`/var/packages/HyperBackup/var/last_result/backup.last`. With
`compose_up_alloy_hyperbackup: true` in `host_vars/nas.yml`, a small container
next to Alloy turns it into `hyperbackup_*` metrics every 5 minutes, and the
stack alerts when a task fails or hasn't succeeded for
`compose_up_monitoring_hyperbackup_max_age_hours` (26 by default: raise it for
a weekly task).

### Synology NAS: containers after a reboot

At boot, Container Manager starts the containers one by one and ignores their
compose dependencies: those sharing the network of their service's `netns`
container fail and stay stopped. With `compose_up_dsm_boot_script: true` in
`host_vars/nas.yml`, `/usr/local/etc/rc.d/compose-netns.sh` starts them during
the 15 minutes after the boot. It leaves alone a service whose `netns` is
stopped, but restarts a single container stopped by hand before the reboot.

Run one pass by hand with
`sudo /usr/local/etc/rc.d/compose-netns.sh run`; its logs are in
`/var/log/messages`, under `compose-netns`.

### Hosts and services

Every host running Alloy is alerted on when it stops reporting (HostSilent),
and every service of its `services` when none of its containers runs
(ServiceDown, from the compose project's name). Also: disk usage
(`compose_up_monitoring_disk_*_percent`), memory, temperature
(`compose_up_monitoring_host_temperature`) and containers restarting in a loop.
Nothing watches the monitoring stack itself: if the VPS or the stack is down,
no alert goes out.

### Backups

After each run, borgmatic's service writes its result to Alloy's textfile
directory (`backup_metrics_dir`). The stack alerts when a run fails, when the
last success is older than `compose_up_monitoring_backup_max_age_hours` (26),
and when a host with `backup_enabled` has never reported.
