venv := ".venv"
venv_path := absolute_path(venv)
venv_bin := venv_path / "bin"
inventory := "inventory/hosts"

export VIRTUAL_ENV := absolute_path(venv_path)
export PATH := venv_bin + ":" + env_var('PATH')

[private]
default:
    @just --list --justfile {{justfile()}}

[private]
check-inventory:
    @test -f {{inventory}} || { echo "{{inventory}} is missing: clone the private inventory repository into inventory/ (see the README)" >&2; exit 1; }

[private]
run_playbook playbook *ARGS: check-inventory
    {{venv_bin}}/ansible-playbook --inventory {{inventory}} {{playbook}} {{ARGS}}


# Create the ansible user used for all other playbooks
[group('playbooks')]
playbook-create-ansible-user *ARGS: (run_playbook "playbooks/create-ansible-user.yml" ARGS)

# Run the main playbook that configures our infrastructure
[group('playbooks')]
playbook-deploy-services *ARGS: check-secrets (run_playbook "playbooks/deploy-services.yml" ARGS)

# Provision the control-server (headscale, headplane, caddy, fail2ban)
[group('playbooks')]
playbook-deploy-control-server *ARGS: check-secrets (run_playbook "playbooks/deploy-control-server.yml" ARGS)

# Prepare the Synology NAS: Borg repositories and the hosts' backup keys
[group('playbooks')]
playbook-deploy-nas *ARGS: check-secrets (run_playbook "playbooks/deploy-nas.yml" ARGS)


# First-ever deployment sequence, before Vaultwarden exists - see docs/bootstrap.md

# Stage A: bootstrap the control-server, skipping roles needing Headscale-generated secrets, reading user-provided ones (OVH keys, headplane cookie) from a local temp file
[group('bootstrap')]
bootstrap-control-server *ARGS: (run_playbook "playbooks/deploy-control-server.yml" "--skip-tags" "needs-secrets" "--extra-vars" "@.bootstrap-secrets.yml" ARGS)

# Stage B: deploy only Vaultwarden (+ tailscale sidecar) on pi4, reading secrets from the local temp file
[group('bootstrap')]
bootstrap-vaultwarden *ARGS: (run_playbook "playbooks/deploy-services.yml" "--limit" "pi4" "-e" "compose_up_only=vault" "--extra-vars" "@.bootstrap-secrets.yml" ARGS)


# Login to Vault

# Setup a virtualenv and install dependencies
[group('tooling')]
venv:
    #!/usr/bin/env bash
    set -euo pipefail
    [[ -d .venv ]] && exit 0
    uv venv
    uv pip install -r requirements.txt
    {{venv_bin}}/ansible-galaxy install -r galaxy.ansible.yml --force

# Refuse commits containing secrets (gitleaks), here and in the inventory
[group('tooling')]
hooks:
    git config core.hooksPath .githooks
    if [ -d inventory/.git ]; then git -C inventory config core.hooksPath "{{justfile_directory()}}/.githooks"; fi

# Run ansible-lint
[group('tooling')]
lint *ARGS:
    {{venv_bin}}/ansible-lint {{ARGS}}

# Check that every secret used by the playbooks exists in rbw (values are never printed)
[group('tooling')]
check-secrets:
    #!/usr/bin/env bash
    set -euo pipefail
    rbw unlock
    rbw sync
    names=$(grep -rhoE "rbw get --field notes [A-Za-z0-9_-]+" inventory/group_vars inventory/host_vars playbooks roles | awk '{print $NF}' | sort -u)
    missing=0
    for name in $names; do
        if [[ -n "$(rbw get --field notes "$name" 2>/dev/null)" ]]; then
            echo "ok       $name"
        else
            echo "MISSING  $name"
            missing=1
        fi
    done
    exit $missing

# Draw the tailnet's ACL rules as worked out from the inventory (out/acl/policy.html).
# `just acl-graph live` also draws the policy Headscale is running and lists the differences
[group('tooling')]
acl-graph mode="": check-inventory
    #!/usr/bin/env bash
    set -euo pipefail
    live=false; [[ "{{mode}}" == "live" ]] && live=true
    {{venv_bin}}/ansible-playbook --inventory {{inventory}} playbooks/acl-graph.yml -e acl_graph_live=$live
    python3 scripts/acl_graph.py out/acl/policy.hujson --labels out/acl/labels.json -o out/acl/policy.html
    if $live; then
        python3 scripts/acl_graph.py out/acl/live.hujson --labels out/acl/labels.json --compare out/acl/policy.hujson -o out/acl/live.html
        xdg-open out/acl/live.html >/dev/null 2>&1 &
    fi
    xdg-open out/acl/policy.html >/dev/null 2>&1 &

# Export information about all hosts, as gathered by Ansible (including variables)
[group('tooling')]
cmdb:
    {{venv_bin}}/ansible --inventory {{inventory}} --module-name ansible.builtin.setup --tree out/ all 2>/dev/null
    {{venv_bin}}/ansible-cmdb --inventory {{inventory}} out/ > overview.html
    @echo "Open overview.html in your browser"

# Find TODOs and comments silencing lints
[group('tooling')]
todo:
    grep --recursive --extended-regexp --ignore-case --line-number --color=always 'noqa|todo' --exclude-dir {{venv}}
