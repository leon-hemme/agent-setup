# cell: where the agents and the code run; holds no secrets.
# Add the project's own toolchain below the marked line.
FROM docker.io/library/node:24-trixie-slim@sha256:ab7098609c8cae66ca95e00e2c3b535cf5993d3e0755da2ff62a7c08b1e24183

ARG CLAUDE_CODE_VERSION=2.1.341
ARG COPILOT_CLI_VERSION=1.0.124

RUN export DEBIAN_FRONTEND=noninteractive && apt-get update \
    && apt-get install -y --no-install-recommends git openssh-client ca-certificates curl netcat-openbsd procps less \
    && rm -rf /var/lib/apt/lists/*
RUN npm install -g "@anthropic-ai/claude-code@${CLAUDE_CODE_VERSION}" "@github/copilot@${COPILOT_CLI_VERSION}" \
    && npm cache clean --force

# The node image's user (uid 1000) becomes 'dev'; no sudo.
RUN usermod -l dev -d /home/dev -m node && groupmod -n dev node \
    && mkdir -p /workspace /ca /ssh && chown dev:dev /workspace /ssh

# Agent policies: owned by root, so the agents can't change them.
COPY guard.js verify.js entrypoint.sh /usr/local/lib/agent-jail/
COPY claude-managed-settings.json /etc/claude-code/managed-settings.json
COPY copilot-policy.json /etc/github-copilot/policy.d/agent-jail.json
COPY ssh_config /etc/ssh/ssh_config.d/agent-jail.conf
RUN chmod 755 /usr/local/lib/agent-jail/*.sh /usr/local/lib/agent-jail/*.js \
    && ln -s /usr/local/lib/agent-jail/verify.js /usr/local/bin/jail-verify \
    && chmod 644 /etc/claude-code/managed-settings.json /etc/github-copilot/policy.d/agent-jail.json

# --- project toolchain (runs as root at build time) ---

USER dev
WORKDIR /workspace
ENTRYPOINT ["/usr/local/lib/agent-jail/entrypoint.sh"]
CMD ["sleep", "infinity"]
