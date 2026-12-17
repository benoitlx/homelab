# Secrets

> [!NOTE]
> Deploying for the very first time? Vaultwarden itself is one of the services
> deployed by these playbooks, so it can't hold any secrets yet on a fresh
> infra. See [bootstrap.md](bootstrap.md) for the chicken-and-egg procedure.

All secrets are stored as items in the `ansible` Vaultwarden vault (self-hosted, no cloud fallback) and fetched at deploy time via:

```
lookup('pipe', 'rbw get --field notes <item name>')
```

The secret value goes in the item's **notes** field (not password), matching the convention already used for `headscale_api_key` in this repo.

Unlock the vault with `rbw unlock` before running a playbook. `rbw` reads from a local copy of the vault, so run `rbw sync` after adding or changing an item in Vaultwarden, otherwise the lookup fails or returns the old value.

## Items to create

| Vaultwarden item name | Value | File | Role |
|---|---|---|---|
| `headscale_api_key` | Headscale API key (`headscale apikeys create`), used by Headplane's admin UI and to mint pre-auth keys on demand for every Tailscale node (hosts and compose services alike) | `roles/headplane/templates/config.yaml.j2`, `roles/headscale_preauthkey/tasks/main.yml` | `headplane`, `headscale_preauthkey` |
| `caddy_ovh_application_key` | OVH API application key (https://api.ovh.com/createToken/) | `inventory/group_vars/all.yml` | `caddy`, `compose_up` |
| `caddy_ovh_application_secret` | OVH API application secret | `inventory/group_vars/all.yml` | `caddy`, `compose_up` |
| `caddy_ovh_consumer_key` | OVH API consumer key | `inventory/group_vars/all.yml` | `caddy`, `compose_up` |
| `headplane_cookie_secret` | 32-char random string for Headplane's session cookie signing | `inventory/group_vars/control_server.yml` | `headplane` |
| `zitadel_masterkey` | Random string, **exactly** 32 characters, used by Zitadel to encrypt data at rest — can't be changed later without losing access to that data | `inventory/group_vars/all.yml` | `compose_up` (zitadel) |
| `zitadel_postgres_password` | Password for Zitadel's Postgres superuser (`postgres`), used once to bootstrap its own dedicated database/role on first start | `inventory/group_vars/all.yml` | `compose_up` (zitadel) |
| `zitadel_db_password` | Password Zitadel assigns to its own dedicated `zitadel` Postgres role | `inventory/group_vars/all.yml` | `compose_up` (zitadel) |
| `zitadel_admin_email` | Email address for Zitadel's initial admin user (only applied on first start) | `inventory/group_vars/all.yml` | `compose_up` (zitadel) |
| `zitadel_admin_password` | Initial password for Zitadel's admin user; you're forced to change it on first login | `inventory/group_vars/all.yml` | `compose_up` (zitadel) |
| `headscale_client_id` | OIDC client id, created for Headscale in Zitadel's console (Headplane reuses it) | `inventory/group_vars/control_server.yml` | `headscale`, `headplane` |
| `headscale_client_secret` | OIDC client secret, created for Headscale in Zitadel's console (Headplane reuses it) | `inventory/group_vars/control_server.yml` | `headscale`, `headplane` |
| `vaultwarden_client_id` | OIDC client id, created for Vaultwarden in Zitadel's console | `inventory/group_vars/all.yml` | `compose_up` (vaultwarden) |
| `vaultwarden_client_secret` | OIDC client secret, created for Vaultwarden in Zitadel's console | `inventory/group_vars/all.yml` | `compose_up` (vaultwarden) |
| `forgejo_client_id` | OIDC client id, created for Forgejo in Zitadel's console; optional, the deployment then sets up Forgejo's Zitadel sign-in | `inventory/group_vars/all.yml` | `compose_up` (forgejo) |
| `forgejo_client_secret` | OIDC client secret, created for Forgejo in Zitadel's console | `inventory/group_vars/all.yml` | `compose_up` (forgejo) |
| `grafana_admin_password` | Grafana's local `admin` account, the way in when Zitadel is down (`openssl rand -base64 24`) | `inventory/host_vars/vps.yml` | `compose_up` (monitoring) |
| `grafana_client_id` | OIDC client id, created for Grafana in Zitadel's console; optional, Grafana then offers the Zitadel sign-in | `inventory/host_vars/vps.yml` | `compose_up` (monitoring) |
| `grafana_client_secret` | OIDC client secret, created for Grafana in Zitadel's console | `inventory/host_vars/vps.yml` | `compose_up` (monitoring) |
| `alertmanager_discord_webhook` | Discord webhook URL where Alertmanager sends alerts (channel settings, Integrations, Webhooks) | `inventory/host_vars/vps.yml` | `compose_up` (monitoring) |
| `nas_snmp_username` | SNMP v3 user of the NAS, read by the monitoring stack's snmp_exporter (`compose_up_monitoring_snmp_*`) |
| `nas_snmp_auth_password` | its authentication password (SHA), at least 8 characters |
| `nas_snmp_priv_password` | its privacy password (AES), at least 8 characters |
| `soulseek_username` | Soulseek account of the music service's slskd (created on first sign-in), see [music.md](music.md) |
| `soulseek_password` | its password |
| `slskd_password` | slskd's web UI password (user `admin`), at least 12 characters |
| `slskd_api_key` | the API key DroppedNeedle uses to drive slskd, at least 16 characters (`openssl rand -hex 32`) |
| `homeassistant_client_id` | OIDC client id, created for Home Assistant in Zitadel's console; optional, the deployment then sets up Home Assistant's Zitadel sign-in (needs the hass-oidc-auth integration, see [zitadel.md](zitadel.md)) | `inventory/group_vars/all.yml` | `compose_up` (homeassistant) |
| `homeassistant_client_secret` | OIDC client secret, created for Home Assistant in Zitadel's console | `inventory/group_vars/all.yml` | `compose_up` (homeassistant) |
| `forgejo_runner_secret` | 40 hex chars (`openssl rand -hex 20`), shared by Forgejo and its Actions runners: Forgejo derives the runner's id and token from it. Changing it registers a new runner, delete the old one in Forgejo | `inventory/group_vars/all.yml` | `forgejo_runner` |
| `vocab_sync_token` | Random string (`openssl rand -base64 24`), the token vocab's devices sync with; also goes into each device's config | `inventory/host_vars/<host>.yml` | `vocab` |
| `backup_passphrase` | Random string (`openssl rand -base64 32`), encrypts the Borg repositories on the NAS. Without it the backups can't be read: also keep a copy outside the homelab (see [backup.md](backup.md)) | `inventory/group_vars/all.yml` | `backup` |
| `nas_become_password` | The DSM password of `svc-ansible`, the admin account Ansible connects with: DSM's sudo asks for it | `inventory/host_vars/nas.yml` | `deploy-nas.yml` (`backup_server`) |
| `forgejo_secret_key` | 64 hex chars (`openssl rand -hex 32`), used by Forgejo to encrypt the secrets it stores in its database (OIDC client secret, 2FA) — can't be changed later | `inventory/group_vars/all.yml` | `compose_up` (forgejo) |

> [!NOTE]
> `headscale_client_id`/`headscale_client_secret` only need to exist once `idp_up: true` is set (see `roles/headscale/defaults/main.yml`) — until then the OIDC block in `config.yaml.j2` is skipped and these lookups never run.

> [!NOTE]
> `vaultwarden_client_id`/`vaultwarden_client_secret` are self-referential: Vaultwarden needs them to reach Zitadel, but they're stored inside Vaultwarden's own vault. During bootstrap (before Zitadel or Vaultwarden's vault exist), leave them as empty strings in `.bootstrap-secrets.yml` — Vaultwarden deploys with SSO disabled while they're empty. Once Zitadel is up and has an OIDC client for Vaultwarden, add the real values as Vaultwarden vault items and redeploy Vaultwarden to pick them up. See [bootstrap.md](bootstrap.md).
