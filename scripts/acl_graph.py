#!/usr/bin/env python3
"""Draws a Headscale ACL policy (HuJSON) as a graph: an HTML page that the
browser renders with Mermaid (loaded from jsDelivr).

    acl_graph.py POLICY [--labels labels.json] [--compare OTHER] -o out.html

Nodes are the policy's sources and destinations (people, hosts, services,
networks), arrows its rules, labelled with the port names of labels.json
(written by playbooks/acl-graph.yml). With --compare, prints the rules that
differ between the two policies.
"""

import argparse
import html
import json
import re
import sys


def load_hujson(path):
    """JSON with // and /* */ comments and trailing commas"""
    text = open(path, encoding="utf-8").read()
    out, i, in_str = [], 0, False
    while i < len(text):
        c = text[i]
        if in_str:
            out.append(c)
            if c == "\\":
                out.append(text[i + 1])
                i += 1
            elif c == '"':
                in_str = False
        elif c == '"':
            in_str = True
            out.append(c)
        elif text.startswith("//", i):
            i = text.find("\n", i)
            if i < 0:
                break
            continue
        elif text.startswith("/*", i):
            i = text.index("*/", i) + 2
            continue
        else:
            out.append(c)
        i += 1
    return json.loads(re.sub(r",(\s*[}\]])", r"\1", "".join(out)))


def split_dst(dst):
    target, _, ports = dst.rpartition(":")
    return target, ports


def flows(policy):
    """{(src, dst target): set of ports}"""
    out = {}
    for rule in policy.get("acls", []):
        if rule.get("action") != "accept":
            continue
        for src in rule.get("src", []):
            for dst in rule.get("dst", []):
                target, ports = split_dst(dst)
                out.setdefault((src, target), set()).update(ports.split(","))
    return out


KINDS = {
    "people": ("Personnes", "#dbeafe"),
    "host": ("Hôtes et machines", "#fef3c7"),
    "service": ("Services", "#dcfce7"),
    "network": ("Réseaux", "#f3f4f6"),
}


def kind(node):
    if node.startswith("tag:svc-"):
        return "service"
    if node.startswith("tag:"):
        return "host"
    if node in ("autogroup:member",) or node.endswith("@") or node.startswith("group:"):
        return "people"
    return "network"


def pretty(node):
    return {
        "autogroup:member": "appareils des personnes",
        "autogroup:internet": "Internet (exit node)",
        "*": "tout le tailnet",
    }.get(node, node.removeprefix("tag:svc-").removeprefix("tag:"))


def port_label(target, ports, labels):
    names = labels.get(target, {})
    parts = []
    for p in sorted(ports, key=lambda p: (p == "*", p.zfill(5))):
        if p == "*":
            parts.append("tous les ports")
        elif p in names:
            parts.append(f"{names[p]} {p}")
        else:
            parts.append(p)
    return "<br>".join(parts)


def node_id(node):
    return "n_" + re.sub(r"[^A-Za-z0-9]", "_", node)


def mermaid(policy, labels):
    edges = flows(policy)
    nodes = set(policy.get("tagOwners", {}))
    for src, dst in edges:
        nodes.update((src, dst))
    lines = ["flowchart LR"]
    for k, (title, color) in KINDS.items():
        members = sorted(n for n in nodes if kind(n) == k)
        if not members:
            continue
        lines.append(f'  subgraph {k}["{title}"]')
        for n in members:
            lines.append(f'    {node_id(n)}["{pretty(n)}"]')
        lines.append("  end")
        lines.append(f"  classDef {k} fill:{color},stroke:#6b7280")
        lines.append(f"  class {','.join(node_id(n) for n in members)} {k}")
    for (src, dst), ports in sorted(edges.items()):
        lines.append(f'  {node_id(src)} -->|"{port_label(dst, ports, labels)}"| {node_id(dst)}')
    return "\n".join(lines)


PAGE = """<!DOCTYPE html>
<html lang="fr"><head><meta charset="utf-8"><title>{title}</title>
<style>body{{font-family:sans-serif;margin:2rem}} .mermaid{{max-width:100%}}</style>
</head><body><h1>{title}</h1>
<p>Une flèche : la source peut ouvrir une connexion vers la destination, sur ces ports.
Un nœud sans flèche sortante ne fait que répondre.</p>
<pre class="mermaid">
{graph}
</pre>
<script type="module">
import mermaid from "https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.esm.min.mjs";
mermaid.initialize({{startOnLoad: true, flowchart: {{htmlLabels: true}}}});
</script></body></html>
"""


def compare(a, b, name_a, name_b):
    fa, fb = flows(a), flows(b)
    diff = []
    for key in sorted(set(fa) | set(fb)):
        pa, pb = fa.get(key, set()), fb.get(key, set())
        if pa != pb:
            src, dst = key
            diff.append(f"  {pretty(src)} -> {pretty(dst)}: {name_a} {','.join(sorted(pa)) or '-'}"
                        f" | {name_b} {','.join(sorted(pb)) or '-'}")
    if diff:
        print(f"Différences entre {name_a} et {name_b} :")
        print("\n".join(diff))
    else:
        print(f"{name_a} et {name_b} autorisent les mêmes flux.")
    return bool(diff)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("policy")
    parser.add_argument("--labels")
    parser.add_argument("--compare")
    parser.add_argument("-o", "--output", required=True)
    args = parser.parse_args()

    policy = load_hujson(args.policy)
    labels = json.load(open(args.labels, encoding="utf-8")) if args.labels else {}
    title = "Règles ACL du tailnet : " + ("en place" if args.compare else "inventaire")
    with open(args.output, "w", encoding="utf-8") as f:
        f.write(PAGE.format(title=title, graph=html.escape(mermaid(policy, labels), quote=False)))
    print(f"Graphe : {args.output}")
    if args.compare:
        compare(load_hujson(args.compare), policy, "inventaire", "en place")


if __name__ == "__main__":
    sys.exit(main())
