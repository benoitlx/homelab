# Roles in Zitadel

Who can sign in where, and with which rights, is decided in Zitadel, with
roles. Services read them from a `groups` claim.

## Projects

One project per group of services used by the same people. On each project,
check:

- **Return user roles during authentication**;
- **Only authorized users can authenticate**: Zitadel then refuses anyone
  without a role in the project, before they reach the service. It's the only
  access control for the services that don't read roles (Vaultwarden, Seerr).

| Project | Applications | Roles | Read by |
|---|---|---|---|
| Medias | Jellyfin, Seerr | `jellyfin-admin`, `jellyfin-user` | Jellyfin's SSO-Auth plugin (Role Claim `groups`) |
| Music | DroppedNeedle | `music-user` | none: Zitadel's *Check authorization on authentication* keeps the others out, roles are set in DroppedNeedle (see [music.md](music.md)) |
| Vault | Vaultwarden | `vault-user` | none: the role only lets its owner sign in. Set the project's id as `vaultwarden_zitadel_project_id`, or Vaultwarden refuses the token ("not a trusted audience") |
| Tailnet | Headscale and Headplane (one application, both redirect URIs) | `tailnet-admin`, `tailnet-user` | Headscale (`headscale_oidc_allowed_groups`); Headplane has its own roles, new users wait for an admin's approval |
| Maison | Home Assistant | `home-admin`, `home-user` | the hass-oidc-auth integration (`compose_up_homeassistant_oidc_*_group`) |
| Forgejo | Forgejo | `forgejo-admin`, `forgejo-user` | Forgejo (`compose_up_forgejo_oidc_admin_group`) |
| Monitoring | Grafana | `monitoring-admin`, `monitoring-viewer` | Grafana (`compose_up_monitoring_*_group`): Admin or Viewer, nobody else gets in |

Role keys can't be changed once created, and they end up in one claim for all
projects: prefix them with the service.

Give the roles in each project, under **Authorizations**.

## The `groups` claim

Zitadel puts the roles in `urn:zitadel:iam:org:project:roles`, as an object
whose keys are the roles. Services expect a list, in `groups`: an Action
builds it. In the organization, **Actions**:

1. **New** action, named `flatRoles` (the same as the function), *Allowed to
   fail* checked (an error then only drops the claim, instead of blocking
   every sign-in):

   ```js
   function flatRoles(ctx, api) {
     if (ctx.v1.user.grants == undefined || ctx.v1.user.grants.count == 0) {
       return;
     }
     let roles = [];
     ctx.v1.user.grants.grants.forEach(grant => {
       grant.roles.forEach(role => roles.push(role));
     });
     api.v1.claims.setClaim('groups', roles);
   }
   ```

2. **Flows**, *Complement Token*: add it to the *Pre Userinfo creation* and
   *Pre access token creation* triggers.

Some services only read the ID token: in their application, **Token
Settings**, check **User Info inside ID Token**, so that `groups` is in it.

## Home Assistant

Home Assistant has no OIDC of its own: the
[hass-oidc-auth](https://github.com/christiaangoossens/hass-oidc-auth)
integration, installed through HACS, provides it. Once
`homeassistant_client_id` is set, the deployment writes its settings in
`config/auth_oidc.yaml` and makes `configuration.yaml` include it
(`auth_oidc: !include auth_oidc.yaml`), replacing an `auth_oidc` block written
by hand; it leaves a backup of `configuration.yaml` next to it, to delete once
Home Assistant runs fine. The rest of `configuration.yaml` isn't touched.

Keep a local admin account in Home Assistant: it's the way in when Zitadel is
down.

## Testing

Test accounts, one per case, each signed in from its own Firefox container
(Zitadel otherwise reuses the session already open):

- one with the `*-user` roles: signed in everywhere, admin nowhere;
- one with a single role: refused by Zitadel in the other projects;
- one without roles: refused everywhere.

Deactivate them afterwards, and delete the accounts they created in the
services.
