"""Reads warden.yaml and the SOPS secrets file; shared by the warden, the SSH agent and the tools."""

import base64
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass, field

from ruamel.yaml import YAML
from ruamel.yaml.error import YAMLError

CONFIG = os.environ.get("JAIL_CONFIG", "/config/warden.yaml")
SECRETS = os.environ.get("JAIL_SECRETS", "/config/secrets.sops.yaml")
PROXY_PORT = 8080
NAME_RE = re.compile(r"^[a-z][a-z0-9_]{0,62}$")
HOST_RE = re.compile(r"^(\*\.)?[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)*$")
REF_RE = re.compile(r"\{(secret|basic):([a-z][a-z0-9_]*)\}")
MIN_PLACEHOLDER = 16


class ConfigError(Exception):
    """A problem in warden.yaml or the secrets file; the message says what to change."""


@dataclass
class Route:
    name: str
    port: int
    upstream: str
    headers: dict


@dataclass
class Placeholder:
    host: str
    placeholder: str
    secret: str


@dataclass
class SshKey:
    secret: str
    hosts: list


@dataclass
class Config:
    allow: list = field(default_factory=list)  # (host pattern, ports)
    routes: list = field(default_factory=list)
    placeholders: list = field(default_factory=list)
    ssh: list = field(default_factory=list)
    known_hosts: str = ""

    def allowed(self, host: str, port: int) -> bool:
        host = host.lower().rstrip(".")
        for pattern, ports in self.allow:
            if port in ports and host_matches(pattern, host):
                return True
        return any(p.host == host and port == 443 for p in self.placeholders)

    def secret_names(self) -> set:
        names = {p.secret for p in self.placeholders} | {k.secret for k in self.ssh}
        for route in self.routes:
            for value in route.headers.values():
                names |= {m.group(2) for m in REF_RE.finditer(value)}
        return names


def host_matches(pattern: str, host: str) -> bool:
    if pattern.startswith("*."):
        return host.endswith(pattern[1:]) and host != pattern[2:]
    return host == pattern


def _host(value, where: str) -> str:
    if not isinstance(value, str) or not HOST_RE.match(value.lower()):
        raise ConfigError(
            f"{where}: '{value}' is not a host name like api.example.com or *.example.com."
        )
    return value.lower()


def _port(value, where: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or not 1 <= value <= 65535:
        raise ConfigError(f"{where}: '{value}' is not a port number (1-65535).")
    return value


def _name(value, where: str) -> str:
    if not isinstance(value, str) or not NAME_RE.match(value):
        raise ConfigError(
            f"{where}: '{value}' is not a secret name (lowercase letters, digits, _)."
        )
    return value


def load_config(path: str = CONFIG) -> Config:
    try:
        with open(path, encoding="utf-8") as f:
            raw = YAML(typ="safe").load(f) or {}
    except FileNotFoundError:
        raise ConfigError(
            f"{path} is missing. Copy warden.yaml from the template next to compose.yaml."
        ) from None
    except YAMLError as e:
        raise ConfigError(f"{path} is not valid YAML: {e}") from None
    if not isinstance(raw, dict):
        raise ConfigError(
            f"{path} must be a mapping with the keys allow, routes, placeholders and ssh."
        )
    unknown = set(raw) - {"allow", "routes", "placeholders", "ssh"}
    if unknown:
        raise ConfigError(
            f"{path}: unknown keys {sorted(unknown)}; allowed are allow, routes, placeholders, ssh."
        )
    cfg = Config()

    for i, entry in enumerate(raw.get("allow") or []):
        where = f"allow[{i}]"
        if isinstance(entry, str):
            entry = {"host": entry}
        if not isinstance(entry, dict):
            raise ConfigError(f"{where}: use a host name or a mapping with host and ports.")
        ports = entry.get("ports", [443])
        if not isinstance(ports, list) or not ports:
            raise ConfigError(f"{where}: ports must be a list such as [443, 22].")
        cfg.allow.append((_host(entry.get("host"), where), {_port(p, where) for p in ports}))

    used_ports = {PROXY_PORT}
    for i, entry in enumerate(raw.get("routes") or []):
        where = f"routes[{i}]"
        if not isinstance(entry, dict):
            raise ConfigError(f"{where}: must be a mapping with name, port, upstream and headers.")
        name = _name(entry.get("name"), where)
        port = _port(entry.get("port"), where)
        if port in used_ports:
            raise ConfigError(
                f"{where}: port {port} is already used; pick another one (8080 is the proxy)."
            )
        used_ports.add(port)
        upstream = entry.get("upstream")
        m = re.match(r"^https://([^/:]+)(:\d+)?/?$", upstream or "")
        if not m:
            raise ConfigError(
                f"{where}: upstream must look like https://api.example.com (https, no path)."
            )
        _host(m.group(1), where)
        headers = entry.get("headers")
        if not isinstance(headers, dict) or not headers:
            raise ConfigError(
                f"{where}: headers must name at least one header, e.g. Authorization."
            )
        for key, value in headers.items():
            if not isinstance(value, str) or not REF_RE.search(value):
                raise ConfigError(
                    f"{where}: header {key} must use {{secret:NAME}} or {{basic:NAME}}."
                )
        cfg.routes.append(
            Route(name, port, upstream.rstrip("/"), {str(k): v for k, v in headers.items()})
        )

    for i, entry in enumerate(raw.get("placeholders") or []):
        where = f"placeholders[{i}]"
        if not isinstance(entry, dict):
            raise ConfigError(f"{where}: must be a mapping with host, placeholder and secret.")
        host = _host(entry.get("host"), where)
        if host.startswith("*."):
            raise ConfigError(f"{where}: placeholders need one exact host, not a wildcard.")
        placeholder = entry.get("placeholder")
        if not isinstance(placeholder, str) or len(placeholder) < MIN_PLACEHOLDER:
            raise ConfigError(
                f"{where}: placeholder must be at least {MIN_PLACEHOLDER} characters, e.g. from 'jail placeholder'."
            )
        cfg.placeholders.append(Placeholder(host, placeholder, _name(entry.get("secret"), where)))

    ssh = raw.get("ssh") or {}
    if ssh:
        if not isinstance(ssh, dict):
            raise ConfigError("ssh: must be a mapping with keys and known_hosts.")
        cfg.known_hosts = ssh.get("known_hosts") or ""
        if not isinstance(cfg.known_hosts, str):
            raise ConfigError(
                "ssh.known_hosts: must be text, one 'host key-type key' line per host."
            )
        for i, entry in enumerate(ssh.get("keys") or []):
            where = f"ssh.keys[{i}]"
            if not isinstance(entry, dict):
                raise ConfigError(f"{where}: must be a mapping with secret and hosts.")
            hosts = entry.get("hosts") or []
            if not isinstance(hosts, list) or not hosts:
                raise ConfigError(f"{where}: hosts must list the hosts this key may be used for.")
            if not cfg.known_hosts:
                raise ConfigError(
                    "ssh.known_hosts is empty; the agent needs the host keys to limit keys to hosts."
                )
            cfg.ssh.append(
                SshKey(_name(entry.get("secret"), where), [_host(h, where) for h in hosts])
            )
    return cfg


def load_secrets(names: set, path: str = SECRETS) -> dict:
    """Decrypts only in memory; returns {name: value} for the requested names."""
    if not names:
        return {}
    if not os.path.exists(path):
        raise ConfigError(f"{path} is missing. Create it with: compose run --rm tools edit")
    try:
        out = subprocess.run(
            ["sops", "decrypt", "--output-type", "json", path],
            check=True,
            capture_output=True,
            text=True,
        ).stdout
    except subprocess.CalledProcessError as e:
        lines = [line.strip() for line in (e.stderr or "").splitlines() if line.strip()]
        detail = " ".join(lines[-3:]) or "no details"
        raise ConfigError(
            f"sops could not decrypt {path}: {detail}\nCheck AGE_KEY_DIR in .env and that the key in it is a recipient in .sops.yaml."
        ) from None
    data = json.loads(out).get("secrets") or {}
    result = {}
    for name in sorted(names):
        entry = data.get(name)
        value = entry.get("value") if isinstance(entry, dict) else None
        if not isinstance(value, str) or not value:
            raise ConfigError(f"Secret '{name}' is used in warden.yaml but has no value in {path}.")
        result[name] = value
    return result


def secrets_from_fd() -> dict:
    """Values handed over by the root start step (jail.py) through an inherited pipe."""
    fd = int(os.environ.pop("JAIL_SECRETS_FD", "-1"))
    if fd < 0:
        return {}
    with os.fdopen(fd, "rb") as f:
        return json.loads(f.read() or b"{}")


def render(template: str, secrets: dict) -> str:
    def sub(m):
        value = secrets[m.group(2)]
        if m.group(1) == "basic":
            return base64.b64encode(value.encode()).decode()
        return value

    return REF_RE.sub(sub, template)


def secret_forms(secrets: dict) -> list:
    """Every form a secret can take on the wire, longest first, for scrubbing responses."""
    forms = set()
    for value in secrets.values():
        forms.add(value)
        forms.add(base64.b64encode(value.encode()).decode())
        if ":" in value:
            forms.add(value.split(":", 1)[1])
    return sorted((f for f in forms if len(f) >= 8), key=len, reverse=True)


def fail(message: str) -> None:
    print(f"error: {message}", file=sys.stderr)
    sys.exit(1)
