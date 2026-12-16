"""Work out the tailnet's ACL rules from the inventory.

Every node gets a tag: tag:svc-<name> for a service's node, tag:<host> for an
inventory host's own node, tag:<machine> for the machines of
headscale_tagged_machines (outside the inventory). What a node may open is
listed by name in `reaches`, on a service or a host:

    reaches: [jellyfin]          # a named port: tag:svc-media:8096
    reaches: [arr]               # a service: all its ports
    reaches: [vocab]             # a host site (caddy_host_sites): its port
    reaches: ["nas:22", "qnap:873"]   # any of these names, explicit ports

Named ports come from the ports.yml next to a compose template
(roles/compose_up/templates/<file>/ports.yml, `name: port`). A service's
ports are 443 when its Caddy sidecar serves HTTPS, its inventory `port` (what
the VPS proxies a public service to) and its named ports.

Glance's node (the glance template) gets its rules from the sites it checks,
the same list as tasks/glance.yml in compose_up.

Anything starting with tag:, autogroup:, group: or holding an @ is passed
through as written.
"""

import os
from urllib.parse import urlsplit

import yaml
from ansible.errors import AnsibleFilterError

PASSTHROUGH = ("tag:", "autogroup:", "group:")


def _short(host):
    return host.split(".")[0]


def _ports(spec, where):
    parts = [p.strip() for p in str(spec).split(",")]
    for p in parts:
        lo, _, hi = p.partition("-")
        if p != "*" and not (lo.isdigit() and (not hi or hi.isdigit())):
            raise AnsibleFilterError(f"{where}: '{spec}' isn't a port list")
    return parts


class _Registry:
    def __init__(self, hosts, machines, templates_dir, base_domain):
        self.base_domain = base_domain
        self.apps = {}  # name -> [(tag, port, service)]
        self.services = {}  # name -> (tag, [ports])
        self.sites = {}  # name -> (tag, port)
        self.nodes = {}  # name -> tag
        self.labels = {}  # tag -> {port: label}
        self.tags = set()

        for host in hosts:
            tag = "tag:" + host["name"]
            self.nodes[host["name"]] = tag
            self.tags.add(tag)
            for site in host["sites"]:
                self.sites[site["name"]] = (tag, str(site["port"]))
                self._label(tag, site["port"], site["name"])
            for svc in host["services"]:
                if not svc.get("headscale_node", True):
                    continue
                tag = "tag:svc-" + svc["name"]
                self.tags.add(tag)
                self.tags.update("tag:" + t for t in svc.get("tags") or [])
                self.nodes[svc["name"]] = tag
                ports = []
                if svc.get("tls", True):
                    ports.append("443")
                    self._label(tag, 443, "https")
                if svc.get("port"):
                    ports.append(str(svc["port"]))
                named = self._named_ports(templates_dir, svc.get("file") or svc["name"])
                for app, port in named.items():
                    ports.append(str(port))
                    self.apps.setdefault(app, []).append((tag, str(port), svc["name"]))
                    self._label(tag, port, app)
                self.services[svc["name"]] = (tag, sorted(set(ports), key=int))

        for name in machines:
            self.nodes[name] = "tag:" + name
            self.tags.add("tag:" + name)

    @staticmethod
    def _named_ports(templates_dir, file):
        path = os.path.join(templates_dir, file, "ports.yml")
        if not os.path.isfile(path):
            return {}
        with open(path, encoding="utf-8") as f:
            return yaml.safe_load(f) or {}

    def _label(self, tag, port, label):
        self.labels.setdefault(tag, {})[str(port)] = label

    def known(self):
        return sorted(set(self.apps) | set(self.services) | set(self.sites) | set(self.nodes))

    def resolve(self, entry, where):
        """One `reaches` entry -> [(tag or raw destination, [ports])]"""
        entry = str(entry)
        if entry.startswith(PASSTHROUGH) or "@" in entry:
            return [(entry, None)]
        name, sep, spec = entry.partition(":")
        if name not in self.known():
            raise AnsibleFilterError(
                f"{where}: unknown name '{name}' in reaches. Known: {', '.join(self.known())}"
            )
        apps = self.apps.get(name, [])
        if len(apps) > 1:
            raise AnsibleFilterError(
                f"{where}: '{name}' is a port of several services "
                f"({', '.join(a[2] for a in apps)}): write <service>:<port>"
            )
        if apps:
            tag, default = apps[0][0], [apps[0][1]]
        elif name in self.services:
            tag, default = self.services[name]
        elif name in self.sites:
            tag, default = self.sites[name][0], [self.sites[name][1]]
        else:
            tag, default = self.nodes[name], None
        if sep:
            return [(tag, _ports(spec, where))]
        if not default:
            raise AnsibleFilterError(
                f"{where}: '{name}' has no known port, write {name}:<ports>"
            )
        return [(tag, default)]

    def resolve_url(self, url, where):
        """A URL Glance checks -> its destination, or nothing off the tailnet"""
        parts = urlsplit(url)
        host = parts.hostname or ""
        suffix = "." + self.base_domain
        if not host.endswith(suffix):
            return []
        port = parts.port or (443 if parts.scheme == "https" else 80)
        return self.resolve(f"{host[: -len(suffix)]}:{port}", where)


def _merge(dests):
    """[(tag, ports)] -> sorted ACL destinations, one per tag"""
    by_tag = {}
    raw = []
    for tag, ports in dests:
        if ports is None:
            raw.append(tag)
            continue
        merged = by_tag.setdefault(tag, set())
        merged.update(ports)
    out = []
    for tag in sorted(by_tag):
        ports = by_tag[tag]
        spec = "*" if "*" in ports else ",".join(sorted(ports, key=lambda p: int(p.split("-")[0])))
        out.append(f"{tag}:{spec}")
    return out + sorted(set(raw))


def tailnet_policy(hosts, machines, templates_dir, headscale_base_domain):
    """hosts: [{name, control, services, reaches, sites, glance_extra}]"""
    reg = _Registry(hosts, machines, templates_dir, headscale_base_domain)
    rules = []

    for host in hosts:
        where = f"host_vars of {host['name']}"
        dests = [d for e in host["reaches"] for d in reg.resolve(e, where)]
        if dests:
            rules.append({"src": "tag:" + host["name"], "dst": _merge(dests), "comment": host["name"]})

        for svc in host["services"]:
            if not svc.get("headscale_node", True):
                continue
            where = f"service {svc['name']} on {host['name']}"
            dests = [d for e in svc.get("reaches") or [] for d in reg.resolve(e, where)]
            comment = svc["name"]
            file = svc.get("file") or svc["name"]
            if file == "glance":
                dests += _site_dests(reg, hosts, [host], where, with_glance=False)
                comment += ", including the sites Glance checks"
            elif file == "monitoring":
                # blackbox_exporter: the same sites, Glance itself and every
                # host's links
                dests += _site_dests(reg, hosts, hosts, where, with_glance=True)
                comment += ", including the sites blackbox_exporter probes"
            if dests:
                rules.append({"src": "tag:svc-" + svc["name"], "dst": _merge(dests), "comment": comment})

    _check_public(reg, hosts, rules)
    return {
        "tags": sorted(reg.tags),
        "rules": rules,
        "labels": reg.labels,
    }


def _site_dests(reg, hosts, extra_from, where, with_glance):
    """Mirrors compose_up's tasks/sites.yml, plus the links outside the
    inventory of the hosts in extra_from. Public services and sites with
    allowed_ips resolve to the VPS's public IP: not tailnet traffic."""
    dests = []
    control = [h for h in hosts if h["control"]]
    for host in hosts:
        for svc in host["services"]:
            file = svc.get("file") or svc["name"]
            if not svc.get("headscale_node", True) or svc.get("public"):
                continue
            if file == "glance" and not with_glance:
                continue
            if file != "glance" and not svc.get("dashboard", True):
                continue
            dests += reg.resolve(f"{svc['name']}:443", where)
        for site in host["sites"]:
            if (not site.get("dashboard", True) or not site.get("tailnet_only", True)
                    or site.get("allowed_ips")):
                continue
            # the site's DNS record points to the VPS's tailnet IP
            dests += [("tag:" + c["name"], ["443"]) for c in control]
    for host in extra_from:
        for site in host["glance_extra"]:
            dests += reg.resolve_url(site.get("url", ""), f"{where}, link {site.get('title')}")
    return dests


def _check_public(reg, hosts, rules):
    """The VPS proxies each public service to its inventory port: forgetting
    that flow in its reaches would take the site down silently."""
    allowed = {}
    for rule in rules:
        for dst in rule["dst"]:
            tag, _, spec = dst.rpartition(":")
            allowed.setdefault((rule["src"], tag), set()).update(spec.split(","))
    for control in (h for h in hosts if h["control"]):
        for host in hosts:
            for svc in host["services"]:
                if not svc.get("public"):
                    continue
                ports = allowed.get(("tag:" + control["name"], "tag:svc-" + svc["name"]), set())
                if "*" not in ports and str(svc.get("port")) not in ports:
                    raise AnsibleFilterError(
                        f"{control['name']} proxies the public service {svc['name']} to port "
                        f"{svc.get('port')}: add '{svc['name']}' to reaches in its host_vars"
                    )


class FilterModule:
    def filters(self):
        return {"tailnet_policy": tailnet_policy}
