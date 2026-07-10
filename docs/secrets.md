# Secrets

> [!NOTE]
> Deploying for the very first time? Vaultwarden itself is one of the services
> deployed by these playbooks, so it can't hold any secrets yet on a fresh
> infra. See [bootstrap.md](bootstrap.md) for the chicken-and-egg procedure.

All secrets are stored as items in the `ansible` Vaultwarden vault (self-hosted, no cloud fallback) and fetched at deploy time via:

```
lookup('community.general.bitwarden', '<item name>', field='notes')[0]
```

The secret value goes in the item's **notes** field (not password), matching the convention already used for `headscale_api_key` in this repo.

## Items to create

| Vaultwarden item name | Value | File | Role |
|---|---|---|---|
| `headscale_api_key` | Headscale API key (`headscale apikeys create`), used by Headplane's admin UI and to mint pre-auth keys on demand for every Tailscale node (hosts and compose services alike) | `roles/headplane/templates/config.yaml.j2`, `roles/headscale_preauthkey/tasks/main.yml` | `headplane`, `headscale_preauthkey` |
| `caddy_ovh_application_key` | OVH API application key (https://api.ovh.com/createToken/) | `group_vars/all.yml` | `caddy`, `compose_up` |
| `caddy_ovh_application_secret` | OVH API application secret | `group_vars/all.yml` | `caddy`, `compose_up` |
| `caddy_ovh_consumer_key` | OVH API consumer key | `group_vars/all.yml` | `caddy`, `compose_up` |
| `headplane_cookie_secret` | 32-char random string for Headplane's session cookie signing | `group_vars/control_server.yml` | `headplane` |
| `pocket_id_encryption_key` | Random string, at least 16 bytes, used by Pocket ID to encrypt data at rest | `group_vars/all.yml` | `compose_up` (pocket-id) |
| `headscale_client_id` | OIDC client id, created for Headscale in Pocket ID's admin UI | `group_vars/control_server.yml` | `headscale` |
| `headscale_client_secret` | OIDC client secret, created for Headscale in Pocket ID's admin UI | `group_vars/control_server.yml` | `headscale` |
| `vaultwarden_client_id` | OIDC client id, created for Vaultwarden in Pocket ID's admin UI | `group_vars/all.yml` | `compose_up` (vaultwarden) |
| `vaultwarden_client_secret` | OIDC client secret, created for Vaultwarden in Pocket ID's admin UI | `group_vars/all.yml` | `compose_up` (vaultwarden) |

> [!NOTE]
> `headscale_client_id`/`headscale_client_secret` only need to exist once `idp_up: true` is set (see `roles/headscale/defaults/main.yml`) — until then the OIDC block in `config.yaml.j2` is skipped and these lookups never run.

> [!NOTE]
> `vaultwarden_client_id`/`vaultwarden_client_secret` are self-referential: Vaultwarden needs them to reach Pocket ID, but they're stored inside Vaultwarden's own vault. During bootstrap (before Pocket ID or Vaultwarden's vault exist), leave them as empty strings in `.bootstrap-secrets.yml` — Vaultwarden deploys fine with SSO simply non-functional. Once Pocket ID is up and has an OIDC client for Vaultwarden, add the real values as Vaultwarden vault items and redeploy Vaultwarden to pick them up. See [bootstrap.md](bootstrap.md).
