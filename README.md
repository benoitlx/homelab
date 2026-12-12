# Homelab Ansible Playbook

![lint-workflow](https://github.com/benoitlx/homelab/actions/workflows/test.yml/badge.svg)

Personnal repository for easy deployment of services running on my homelab.
This playbook specifically target [raspberry pi][rpi] and machines on [fedora][fedora], but it should works fine for any [debian][debian] based machine.

My homelab heavily rely on [tailscale] with a self-hosted control server (see [headscale]) on a VPS to connect every devices to each other.

## Architecture overview

![](/docs/assets/architecture.svg)

## Deployment

### Prerequisites

On the computer running the playbooks :
- A python virtualenv with the [requirements](./requirements.txt) installed (`just venv`) (uses [uv])
- `figlet` and `lolcat` installed, to generate beautiful ASCII art in the MOTD banner
- The [rust bitwarden client][rbw] for secrets management
    - You will need to unlock your vault before running playbooks containing secrets
- Recommended: the [`just`][just-manual] command runner

On the managed servers:
- An `ansible` user account with passwordless sudo (`just playbook-create-ansible-user`) use `--ask-become-pass` while running this role for the first time on a fresh fedora 41 install.
- For backups, necessary [`borg`][borg] repositories need to be present in the right location under `/mnt/tailscale/benoitlx.github/{{ backup_host }}/repo.borg/`

To develop on your computer :
  - A Python virtualenv with the [requirements](./requirements.txt) installed (`just venv`)
  - Recommended: Visual Studio Code with the [`Ansible` extension][ansible-vscode-extension] (you should be prompted to install it when opening the project)

### Usage

The [inventory][inventory] (hosts, their variables and the shared variables) is private: it lives in its own repository, cloned into `inventory/`, which this repository ignores. It never goes to GitHub, but it's versioned (on a self-hosted Forgejo here):

```bash
git clone <private inventory repository> inventory
```

Starting from scratch, create it from the examples:

```bash
mkdir inventory && cd inventory && git init
touch hosts   # then list your hosts in it
cp -r ../group_vars_example group_vars
mkdir host_vars
```

It must contain:
- `inventory/hosts`, with the target hostnames;
- `inventory/group_vars/`, the shared variables (see [`group_vars_example`](group_vars_example/));
- `inventory/host_vars/`, with one yaml file per host indicating which service to run on it (see [`host_vars_example`](host_vars_example/)).

Secrets never go in the inventory, even though it's private: variables only reference them in Vaultwarden (see [docs/secrets.md](docs/secrets.md)).

Here is an example of what should be inside these files for running the [homeassistant](/roles/compose_up/templates/homeassistant/homeassistant.yml.j2) service using the specified compose file.

```yaml
# yaml-language-server: $schema=../../host_vars_example/schema.json

services:
  - name: home
    file: homeassistant
    public: true
    port: 8123
```

A full example is available [here](/host_vars_example/example.com.yml), as well as a [json-schema](/host_vars_example/schema.json).

> [!WARNING]
> Even if you don't want to deploy services on a device you should create this file with `services:`

The control-server (Headscale, Caddy, fail2ban) and the rest of the machines are deployed by two separate playbooks:

- `just playbook-deploy-control-server` provisions the control-server
- `just playbook-deploy-services` provisions every other machine, compose services included

Ansible runs the system `ssh`, so `~/.ssh/config` applies to the playbooks too. From far away, when the direct tailnet path to the homelab is slow for uploads (every task uploads its module), a `ProxyJump` through the control server there can make deployments several times faster.

To deploy a single compose service, add `-e compose_up_only=<service name>`.

> [!NOTE]
> Deploying for the very first time ? All secrets live in a self-hosted Vaultwarden vault, which is itself one of the services deployed by these playbooks, so there's a specific order to follow, see [docs/bootstrap.md](docs/bootstrap.md).

## TODO

- [x] solve the issue I opened on ansible-role-tailscale (https://github.com/artis3n/ansible-role-tailscale/issues/517)
- [ ] role for installing seeed-voicecard driver
    - forked driver (working on pi4 with bookworm) : https://github.com/Wartem/seeed-voicecard
    - The forked driver remove the headphone drive. To reanable it search for snc_bcmxxxx in `/etc/modprobe.d/`
- [ ] watchtower
- [x] move from bw cli to rbw cli
- [ ] borgmatic config template
    - add a `backup: true or false` in the host yaml
    - get the backup `ping_url` from vaultwarden (in order to get notification in case of backup failing from uptime kuma)
- [ ] automatic mount of tailscale share under `/mnt/tailscale` (for backups)
    - need to install `davfs2` and specify the good entry in `/etc/fstab`
- [ ] update json-schema with the `no_backup` option
- [ ] better explain the backup process in the readme
- [ ] Update figure

## Acknowledgements and Inspirations

- [Rezoleo's playbook](https://github.com/rezoleo/ansible-playbooks/)
- [tailscale ansible role](https://github.com/artis3n/ansible-role-tailscale)

[just-manual]: https://just.systems/man/en/
[rbw]: https://github.com/doy/rbw
[ansible-vscode-extension]: https://marketplace.visualstudio.com/items?itemName=redhat.ansible
[inventory]: https://docs.ansible.com/ansible/latest/inventory_guide/intro_inventory.html
[homeassistant]: https://www.home-assistant.io/
[remote-gpio]: https://gpiozero.readthedocs.io/en/stable/remote_gpio.html
[jellyfin]: https://jellyfin.org/
[jellyseer]: https://github.com/Fallenbagel/jellyseerr
[arr]: https://wiki.servarr.com/
[qbittorrent]: https://github.com/qbittorrent/qBittorrent/
[faster-whisper]: https://github.com/SYSTRAN/faster-whisper
[ollama]: https://ollama.com/
[debian]: https://www.debian.org/
[fedora]: https://fedoraproject.org/
[rpi]: https://www.raspberrypi.org/
[wizarr]: https://github.com/Wizarrrr/wizarr
[open-webui]: https://github.com/open-webui/open-webui
[piper]: https://github.com/rhasspy/piper
[borg]: https://www.borgbackup.org/
[tailscale]: https://tailscale.com/
[headscale]: https://headscale.net/stable/
[uv]: https://docs.astral.sh/uv/
