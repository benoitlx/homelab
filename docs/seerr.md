# Seerr: sign-in with Zitadel

[Seerr](https://docs.seerr.dev/) (Overseerr and Jellyseerr merged) takes
requests for films and series and sends them to Radarr and Sonarr. Its
OpenID Connect sign-in is only in the `preview-new-oidc` image tag for now,
and has no settings page: it's set in `settings.json`, by hand.

Without it, Seerr checks a user's Jellyfin password, which accounts created
by Jellyfin's SSO plugin don't have.

## Zitadel

In the project of the Jellyfin application (same roles, same people):

1. New application, type **Web**, authentication method **Code**.
2. Redirect URIs:
   - `https://<service name>.<public_base_domain>/login`
   - `https://<service name>.<public_base_domain>/profile/settings/linked-accounts`
3. Keep its client ID and secret in Vaultwarden.

## Seerr

1. Deploy, open Seerr, and go through its setup with Jellyfin
   (`http://<jellyfin node>.<headscale_base_domain>:8096`) and the local admin
   account it asks for: it's the way in if Zitadel is down.
2. **Settings → Network**: enable proxy support. Seerr sits behind its Caddy
   sidecar, and would otherwise send Zitadel an `http://` redirect URI.
3. Stop the container, then edit `config/seerr/settings.json` in the
   service's directory: set `"oidcLogin": true` in `main`, and add the
   provider:

   ```json
   "oidc": {
     "providers": [
       {
         "slug": "zitadel",
         "name": "Zitadel",
         "issuerUrl": "https://<zitadel domain>",
         "clientId": "<client id>",
         "clientSecret": "<client secret>",
         "newUserLogin": true
       }
     ]
   }
   ```

   `newUserLogin` lets someone without a Seerr account in, creating it.
4. Start it again. The sign-in page gets a Zitadel button; an existing
   account links Zitadel from Profile → Settings → Linked accounts.

Permissions (admin, auto-approval, request limits) are set in Seerr's users
page: the roles in Zitadel's token aren't read.

The preview's settings format may change before OIDC reaches a stable
release: then move to that release's version tag, and check this page
against its documentation.
