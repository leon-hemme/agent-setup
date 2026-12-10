# Warden, SSH agent and tools: holds the secrets; the cell never runs this image.
FROM docker.io/mitmproxy/mitmproxy:12.3.1@sha256:e2f810b6e618258dd4980716da143c4a8de0edcb3243264baea398e2185bbbfb

ARG SOPS_VERSION=3.13.3
ARG SOPS_SHA256_AMD64=e5bec3346a873ae91d871550f3e698c1aad962aff462a080e40f25fde17fef6b
ARG SOPS_SHA256_ARM64=53b0abacd38ef1b12a66d6c100956691b9cefce018d91f81e73ddf7438b94d77

USER root
RUN export DEBIAN_FRONTEND=noninteractive && apt-get update \
    && apt-get install -y --no-install-recommends age openssh-client nano curl ca-certificates \
    && rm -rf /var/lib/apt/lists/*
RUN set -eu; arch=$(dpkg --print-architecture); \
    case "$arch" in amd64) sum=$SOPS_SHA256_AMD64 ;; arm64) sum=$SOPS_SHA256_ARM64 ;; *) echo "unsupported: $arch"; exit 1 ;; esac; \
    curl -fsSLo /usr/local/bin/sops "https://github.com/getsops/sops/releases/download/v${SOPS_VERSION}/sops-v${SOPS_VERSION}.linux.${arch}"; \
    echo "$sum  /usr/local/bin/sops" | sha256sum -c -; \
    chmod 755 /usr/local/bin/sops

COPY jail_config.py warden_addon.py jail.py /opt/agent-jail/
RUN chmod 755 /opt/agent-jail/jail.py && ln -s /opt/agent-jail/jail.py /usr/local/bin/jail \
    && mkdir -p /home/mitmproxy/.mitmproxy /warden-ca /ssh /keys /config \
    && chown mitmproxy:mitmproxy /home/mitmproxy/.mitmproxy /warden-ca /ssh

ENV HOME=/home/mitmproxy EDITOR=nano SOPS_AGE_KEY_FILE=/keys/keys.txt PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
# Starts as root only to read the age key; jail.py then drops to 'mitmproxy' (gosu).
WORKDIR /config
ENTRYPOINT ["jail"]
CMD ["--help"]
