#!/bin/sh
# Trust the warden's CA (only used for placeholder hosts), then run the command.
set -eu
ca=/ca/warden-ca.pem
bundle=/tmp/agent-jail-ca-bundle.pem
i=0
while [ ! -s "$ca" ] && [ $i -lt 30 ]; do
    sleep 1
    i=$((i + 1))
done
if [ -s "$ca" ]; then
    cat /etc/ssl/certs/ca-certificates.crt "$ca" >"$bundle"
else
    echo "agent-jail: the warden CA is missing; placeholder hosts will fail TLS checks." >&2
    cp /etc/ssl/certs/ca-certificates.crt "$bundle"
fi
# JAIL_GIT_ROUTES="ROUTE=REMOTE ...": git sends REMOTE URLs to the warden route instead.
for pair in ${JAIL_GIT_ROUTES:-}; do
    git config --global --replace-all "url.${pair%%=*}.insteadOf" "${pair#*=}"
done
exec "$@"
