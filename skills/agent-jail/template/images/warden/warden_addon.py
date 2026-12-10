"""mitmproxy addon: egress allowlist, header injection for routes, placeholder substitution, response scrubbing."""

import logging
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(__file__))

import jail_config
from mitmproxy import ctx, http, tls
from mitmproxy.proxy.mode_specs import ReverseMode

log = logging.getLogger("warden")
REMOVED = "[removed-by-warden]"
CA_PUBLIC = "/warden-ca/warden-ca.pem"


class Warden:
    def __init__(self):
        try:
            self.cfg = jail_config.load_config()
            secrets = jail_config.secrets_from_fd()
            missing = self.cfg.secret_names() - {k.secret for k in self.cfg.ssh} - set(secrets)
            if missing:
                raise jail_config.ConfigError(
                    f"secrets missing at start: {sorted(missing)}; restart the warden."
                )
        except jail_config.ConfigError as e:
            jail_config.fail(str(e))
        self.routes = {
            r.port: {k: jail_config.render(v, secrets) for k, v in r.headers.items()}
            for r in self.cfg.routes
        }
        self.placeholders = {}
        for p in self.cfg.placeholders:
            self.placeholders.setdefault(p.host, []).append((p.placeholder, secrets[p.secret]))
        self.forms = [f.encode() for f in jail_config.secret_forms(secrets)]
        self.reverse_back = {
            real.encode(): ph.encode() for pairs in self.placeholders.values() for ph, real in pairs
        }
        del secrets

    def running(self):
        src = os.path.join(
            ctx.options.confdir.replace("~", os.environ.get("HOME", "/home/mitmproxy")),
            "mitmproxy-ca-cert.pem",
        )
        if os.path.isdir(os.path.dirname(CA_PUBLIC)) and os.path.exists(src):
            shutil.copyfile(src, CA_PUBLIC + ".tmp")
            os.replace(CA_PUBLIC + ".tmp", CA_PUBLIC)
        routes, hosts = len(self.routes), len(self.placeholders)
        log.info(
            "warden ready: %d %s, %d placeholder %s",
            routes,
            "route" if routes == 1 else "routes",
            hosts,
            "host" if hosts == 1 else "hosts",
        )

    @staticmethod
    def _route_port(flow):
        mode = flow.client_conn.proxy_mode
        return mode.listen_port() if isinstance(mode, ReverseMode) else None

    def _deny(self, flow, host, port):
        log.warning("blocked %s:%s (not in allow list)", host, port)
        flow.response = http.Response.make(
            403,
            f"Blocked by the warden: {host}:{port} is not in the allow list.\n"
            "To allow it, add the host to 'allow' in warden.yaml and restart the warden.\n",
            {"content-type": "text/plain"},
        )

    def http_connect(self, flow: http.HTTPFlow):
        host, port = flow.request.host, flow.request.port
        if not self.cfg.allowed(host, port):
            self._deny(flow, host, port)

    def tls_clienthello(self, data: tls.ClientHelloData):
        # Only hosts with placeholders are decrypted; everything else passes through untouched.
        sni = (data.client_hello.sni or "").lower()
        if sni not in self.placeholders:
            data.ignore_connection = True

    def requestheaders(self, flow: http.HTTPFlow):
        port = self._route_port(flow)
        if port is not None:
            for name in list(self.routes[port]):
                flow.request.headers.pop(name, None)
            for name, value in self.routes[port].items():
                flow.request.headers[name] = value
            return
        if flow.request.method != "CONNECT" and not self.cfg.allowed(
            flow.request.host, flow.request.port
        ):
            self._deny(flow, flow.request.host, flow.request.port)

    def request(self, flow: http.HTTPFlow):
        if self._route_port(flow) is not None or flow.response is not None:
            return
        pairs = self.placeholders.get(flow.request.host.lower())
        if not pairs or flow.request.scheme != "https":
            return
        for ph, real in pairs:
            for name, value in flow.request.headers.items(multi=True):
                if ph in value:
                    flow.request.headers.set_all(
                        name, [v.replace(ph, real) for v in flow.request.headers.get_all(name)]
                    )
            if ph in flow.request.path:
                flow.request.path = flow.request.path.replace(ph, real)
            content = flow.request.content
            if content and ph.encode() in content:
                flow.request.content = content.replace(ph.encode(), real.encode())

    def response(self, flow: http.HTTPFlow):
        injected = (
            self._route_port(flow) is not None or flow.request.host.lower() in self.placeholders
        )
        if not injected or flow.response is None:
            return
        for name, value in list(flow.response.headers.items(multi=True)):
            new = self._scrub(value.encode()).decode(errors="replace")
            if new != value:
                flow.response.headers[name] = new
        content = flow.response.content
        if content:
            new = self._scrub(content)
            if new != content:
                log.warning("removed a secret from a response of %s", flow.request.host)
                flow.response.content = new

    def _scrub(self, data: bytes) -> bytes:
        for real, ph in self.reverse_back.items():
            data = data.replace(real, ph)
        for form in self.forms:
            data = data.replace(form, REMOVED.encode())
        return data


addons = [Warden()]
