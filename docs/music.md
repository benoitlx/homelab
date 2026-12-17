# Music: DroppedNeedle and slskd

[DroppedNeedle](https://github.com/DroppedNeedle/DroppedNeedle) takes requests
for an album or a single track, downloads them with
[slskd](https://github.com/slskd/slskd) (Soulseek), checks and tags the files
into the library, and serves the library to the apps: OpenSubsonic (Symfonium,
Feishin, Music Assistant) and a Jellyfin-compatible API (Finamp). Both run on
the NAS (`templates/droppedneedle`), on one tailnet node, `music`:

| URL | What |
|---|---|
| `https://music.<domain>` | DroppedNeedle: requests, library, web player, settings |
| `http://music.<headscale_base_domain>:5030` | slskd's web UI (user `admin`) |

They write as svc-arr, like the arrs, in the media share mounted as `/data`:
the library is `/data/musiques` (`30_media/musiques`), slskd's downloads
`/data/telechargements/slskd/`. slskd shares the library, read-only.

Jellyfin keeps the films and series. Don't give it a music library on the same
folder: playlists and favourites would live in two places that don't sync.

## Before the first deployment

1. Create the Vaultwarden items (see [secrets.md](secrets.md)):
   `soulseek_username`, `soulseek_password` (a new Soulseek account is created
   on first sign-in: pick an unused name), `slskd_password` (`openssl rand
   -base64 18`) and `slskd_api_key` (`openssl rand -hex 32`).
2. Deploy: `just playbook-deploy-nas -e compose_up_only=music`, then add the DNS
   record `music.<domain>` like the other private services, and redeploy
   Glance (pi4) for its tile and the Soulseek link.
3. Incoming Soulseek connections: allow TCP 50300 in DSM's firewall, and
   forward TCP 50300 to the NAS on the router (like qBittorrent's 6881).

## First sign-in (DroppedNeedle's UI)

The first account created becomes the admin: create it right away, before
anyone else can reach the page. Then, in Settings:

- **Security → Public address**: `https://music.<domain>`.
- **Download Client → slskd**: URL `http://localhost:5030`, API key the value
  of `slskd_api_key`. Test, save, enable.
- **Library**: add `/data/musiques`, scan. Turn on the library management
  (tags, artwork, file names) once the preview looks right.
- **Streaming to apps**: turn it on (transcoding included).

## Sign-in with Zitadel

DroppedNeedle reads no roles from the identity provider: every new account is
a User (requests wait for approval), promote people in Settings → Users. To
keep the music to the family, let Zitadel refuse the others:

1. In Zitadel, a project **Music** with the role `music-user`, and *Check
   authorization on authentication* on. Grant the role to the family.
2. In it, an application **DroppedNeedle**, type Web, authentication method
   **CODE** (PKCE), redirect URI
   `https://music.<domain>/api/v3/auth/oidc/callback`.
3. In DroppedNeedle, Settings → Security → Single Sign-On (OIDC): issuer
   `https://<zitadel_domain>`, the client id (and secret if any), scopes
   `openid email profile`, then **Allow login with SSO**.

An existing account is joined on SSO sign-in only when Zitadel marks the email
verified.

## The apps

Apps never use the account password: each person creates an **app password**
per device in Profile → Connect Apps.

| App | Server type | Address |
|---|---|---|
| Symfonium (Android) | OpenSubsonic | `https://music.<domain>` |
| Feishin (Linux) | OpenSubsonic (Navidrome/Subsonic) | `https://music.<domain>` |
| Music Assistant (Home Assistant) | Subsonic provider | `https://music.<domain>` |
| Finamp | Jellyfin | `https://music.<domain>` |

## Monitoring and backups

The tile, the HTTPS probe and the ServiceDown alert come from the inventory
like every service.

The NAS has no borgmatic: its Hyper Backup task copies `/docker` to the QNAP,
so DroppedNeedle's configuration and database (`cache/library.db`: requests,
playlists, history; DroppedNeedle also keeps its own backups in `cache/`)
leave the NAS with it. `30_media` isn't in that task: add `30_media/musiques`
to it if the library should survive the NAS.
