"""Clean an n8n workflow export.

Each step has a name so it can be switched off with --skip:

  pin-data         remove pinData (saved sample output, often real customer data)
  static-data      remove staticData (run state: cursors, last-seen ids, tokens)
  ids              remove ids that only exist on the source instance (workflow id,
                   versionId, instanceId, timestamps, owner/project info, node webhookId)
  credential-ids   keep credential type and name, drop the instance-specific id
  active           set "active" to false so an import never starts triggers by itself
  secrets          replace hard-coded secrets in node parameters with a placeholder

Nothing else is changed: node order, positions, parameters, expressions and
connections stay as they are. Running the cleaner twice gives the same result.
"""

from __future__ import annotations

import copy
import re
from dataclasses import dataclass
from typing import Any

from . import secrets as S

STEPS = ("pin-data", "static-data", "ids", "credential-ids", "active", "secrets")
TOP_LEVEL_IDS = ("id", "versionId", "versionCounter", "instanceId", "createdAt", "updatedAt", "triggerCount", "shared", "homeProject", "isArchived", "activeVersionId", "activeVersion", "scopes")
DEFAULT_PLACEHOLDER = "REPLACE_ME"


@dataclass(frozen=True)
class Change:
    step: str
    path: str
    detail: str


# name=value / name: "value" inside URLs, query strings and code
ASSIGNMENT = re.compile(
    r"(?i)(?P<head>\b(?:api[_-]?key|apikey|access[_-]?token|auth[_-]?token|client[_-]?secret|secret[_-]?key|secret|password|passwd|token)\b[\"']?\s*[=:]\s*[\"']?)"
    r"(?P<val>[A-Za-z0-9._~+/-]{12,})"
)


def _redact_text(text: str, placeholder: str) -> tuple[str, list[str]]:
    """Replace known token shapes inside free text. Returns (new text, kinds found)."""
    kinds: list[str] = []
    out = text
    for label, rx in S.TOKEN_PATTERNS:
        def sub(m: re.Match, label=label) -> str:
            frag = m.group(0)
            if label == "URL with password":
                scheme, rest = frag.split("://", 1)
                userinfo, host = rest.split("@", 1)
                user, pw = userinfo.split(":", 1)
                if S.is_placeholder(pw) or pw.lower() in {"password", "pass", "secret", "user", "username"}:
                    return frag
                kinds.append(label)
                return f"{scheme}://{user}:{placeholder}@{host}"
            kinds.append(label)
            return placeholder
        out = rx.sub(sub, out)

    def bearer(m: re.Match) -> str:
        if S.is_placeholder(m.group(1)):
            return m.group(0)
        kinds.append("Bearer token")
        return "Bearer " + placeholder

    out = S.BEARER.sub(bearer, out)

    def assign(m: re.Match) -> str:
        val = m.group("val")
        if placeholder in val or S.is_placeholder(val) or not any(c.isdigit() for c in val) or not any(c.isalpha() for c in val):
            return m.group(0)
        kinds.append("secret assignment")
        return m.group("head") + placeholder

    out = ASSIGNMENT.sub(assign, out)
    return out, kinds


def _is_expression(v: str) -> bool:
    return v.lstrip().startswith("=")


def _walk_params(node: Any, path: str, placeholder: str, changes: list[Change]) -> Any:
    if isinstance(node, str):
        new, kinds = _redact_text(node, placeholder)
        if kinds:
            changes.append(Change("secrets", path, ", ".join(sorted(set(kinds)))))
        return new
    if isinstance(node, list):
        out = []
        for i, item in enumerate(node):
            out.append(_walk_params(item, f"{path}[{i}]", placeholder, changes))
        # n8n stores headers / query params as [{name, value}] pairs
        for i, item in enumerate(out):
            if isinstance(item, dict) and isinstance(item.get("name"), str) and isinstance(item.get("value"), str):
                name, val = item["name"], item["value"]
                if S.SECRET_NAME.search(name) and S.plausible_secret(val) and placeholder not in val:
                    out[i] = {**item, "value": _keep_scheme(val, placeholder)}
                    changes.append(Change("secrets", f"{path}[{i}].value", f"value of '{name}'"))
        return out
    if isinstance(node, dict):
        out = {}
        for k, v in node.items():
            p = f"{path}.{k}" if path else k
            if isinstance(v, str) and k.lower() in S.DIRECT_NAMES and S.plausible_secret(v) and placeholder not in v:
                out[k] = _keep_scheme(v, placeholder)
                changes.append(Change("secrets", p, f"'{k}' field"))
            else:
                out[k] = _walk_params(v, p, placeholder, changes)
        return out
    return node


def _keep_scheme(value: str, placeholder: str) -> str:
    m = re.match(r"(Bearer|Basic|Token|Key|Bot)\s+\S+$", value.strip(), re.I)
    return f"{m.group(1)} {placeholder}" if m else placeholder


def clean(wf: dict, skip: set[str] | frozenset[str] = frozenset(), placeholder: str = DEFAULT_PLACEHOLDER,
          scrub_pin_data: bool = False) -> tuple[dict, list[Change]]:
    """Return (cleaned copy, changes). The input is not modified.

    scrub_pin_data=True: the pin-data step keeps pinData and masks emails, phone numbers and
    secrets inside it instead of removing it."""
    wf = copy.deepcopy(wf)
    changes: list[Change] = []

    def on(step: str) -> bool:
        return step not in skip

    if on("pin-data") and "pinData" in wf and scrub_pin_data:
        from .pin import scrub
        wf["pinData"], counts = scrub(wf["pinData"], placeholder, _redact_text)
        if counts:
            detail = ", ".join(f"{kind}s: {n}" for kind, n in sorted(counts.items()))
            changes.append(Change("pin-data", "pinData", f"kept; masked {detail}"))
    elif on("pin-data") and "pinData" in wf:
        pin = wf.pop("pinData")
        nodes = len(pin) if isinstance(pin, dict) else 0
        items = sum(len(v) for v in pin.values() if isinstance(v, list)) if isinstance(pin, dict) else 0
        changes.append(Change("pin-data", "pinData", f"{items} pinned item(s) on {nodes} node(s)"))
    if on("static-data") and "staticData" in wf:
        wf.pop("staticData")
        changes.append(Change("static-data", "staticData", "run state removed"))
    if on("ids"):
        for k in TOP_LEVEL_IDS:
            if k in wf:
                del wf[k]
                changes.append(Change("ids", k, "removed"))
        meta = wf.get("meta")
        if isinstance(meta, dict) and "instanceId" in meta:
            del meta["instanceId"]
            changes.append(Change("ids", "meta.instanceId", "removed"))
            if not meta:
                del wf["meta"]
    if on("active") and wf.get("active") is True:
        wf["active"] = False
        changes.append(Change("active", "active", "true -> false"))
    nodes = wf.get("nodes")
    if isinstance(nodes, list):
        for i, node in enumerate(nodes):
            if not isinstance(node, dict):
                continue
            label = node.get("name") if isinstance(node.get("name"), str) else str(i)
            if on("ids") and "webhookId" in node:
                del node["webhookId"]
                changes.append(Change("ids", f"nodes[{label}].webhookId", "removed"))
            creds = node.get("credentials")
            if on("credential-ids") and isinstance(creds, dict):
                for ctype, ref in creds.items():
                    if isinstance(ref, dict) and "id" in ref:
                        del ref["id"]
                        changes.append(Change("credential-ids", f"nodes[{label}].credentials.{ctype}", "id removed, name kept"))
            if on("secrets") and "parameters" in node:
                sub: list[Change] = []
                node["parameters"] = _walk_params(node["parameters"], "parameters", placeholder, sub)
                changes.extend(Change(c.step, f"nodes[{label}].{c.path}", c.detail) for c in sub)
    return wf, changes
