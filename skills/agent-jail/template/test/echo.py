"""Selftest upstream: HTTPS echo that answers with hashes of what it received (and the raw values, to test scrubbing)."""

import datetime
import hashlib
import http.server
import json
import ssl

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

key = ec.generate_private_key(ec.SECP256R1())
name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "upstream")])
now = datetime.datetime.now(datetime.UTC)
cert = (
    x509.CertificateBuilder()
    .subject_name(name)
    .issuer_name(name)
    .public_key(key.public_key())
    .serial_number(x509.random_serial_number())
    .not_valid_before(now - datetime.timedelta(days=1))
    .not_valid_after(now + datetime.timedelta(days=2))
    .add_extension(
        x509.SubjectAlternativeName([x509.DNSName("upstream"), x509.DNSName("other")]), False
    )
    .add_extension(x509.BasicConstraints(ca=True, path_length=None), True)
    .sign(key, hashes.SHA256())
)
with open("/out/upstream-ca.pem", "wb") as f:
    f.write(cert.public_bytes(serialization.Encoding.PEM))
with open("/tmp/key.pem", "wb") as f:
    f.write(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
with open("/tmp/cert.pem", "wb") as f:
    f.write(cert.public_bytes(serialization.Encoding.PEM))


class Handler(http.server.BaseHTTPRequestHandler):
    def _answer(self):
        length = int(self.headers.get("content-length") or 0)
        body = self.rfile.read(length).decode(errors="replace") if length else ""
        auth = self.headers.get("authorization") or ""
        data = {
            "host": self.headers.get("host"),
            "path": self.path,
            "authorization": auth,
            "authorization_sha256": hashlib.sha256(auth.encode()).hexdigest() if auth else "",
            "body": body,
            "sha256": {
                "x-key": hashlib.sha256((self.headers.get("x-key") or "").encode()).hexdigest(),
                "path": hashlib.sha256(self.path.encode()).hexdigest(),
                "body": hashlib.sha256(body.encode()).hexdigest(),
            },
        }
        out = json.dumps(data).encode()
        self.send_response(200)
        self.send_header("content-type", "application/json")
        self.send_header("x-echo-auth", auth)
        self.send_header("content-length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

    do_GET = do_POST = _answer

    def log_message(self, *args):
        pass


ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
ctx.load_cert_chain("/tmp/cert.pem", "/tmp/key.pem")
server = http.server.ThreadingHTTPServer(("0.0.0.0", 8443), Handler)
server.socket = ctx.wrap_socket(server.socket, server_side=True)
print("echo ready", flush=True)
server.serve_forever()
