#!/usr/bin/env bash
set -euo pipefail

install_proxsaver() {
    [[ $EUID == 0 && -f /etc/pve/local/pve-ssl.pem ]] || {
        echo 'Run as root on the Proxmox VE node.' >&2
        return 1
    }
    umask 077
    local dir=/root/proxsaver ip host token
    tmp=$(mktemp -d)
    trap 'rm -rf -- "$tmp"' EXIT
    curl -fsSL --retry 3 https://codeload.github.com/pfurpass/ProxSaver/tar.gz/refs/heads/main -o "$tmp/source.tar.gz"
    tar -xzf "$tmp/source.tar.gz" -C "$tmp" --strip-components=1 --no-same-owner
    cd "$tmp"
    if ! dpkg-query -W -f='${Status}\n' python3-venv iputils-ping 2>/dev/null | grep -c 'install ok installed' | grep -qx 2; then
        apt-get update
        apt-get install -y python3-venv iputils-ping
    fi
    ip=$(getent ahostsv4 "$(hostname)" | awk 'NR==1 {print $1}')
    [[ -n "$ip" ]] || { echo 'Cannot resolve the node IPv4 address.' >&2; return 1; }
    host=$ip
    if [[ -f /etc/pve/local/pveproxy-ssl.pem ]]; then
        host=$(hostname -f)
        openssl x509 -in /etc/pve/local/pveproxy-ssl.pem -checkhost "$host" -noout | grep -q 'does match' || {
            echo 'Custom certificate must match the node FQDN.' >&2
            return 1
        }
    fi
    if ! systemctl is-active --quiet proxsaver.service && ss -ltnH "sport = :8000" | grep -q .; then
        echo "Port 8000 already in use. Stop the previous process first." >&2
        return 1
    fi
    install -d -m 700 "$dir" "$dir/templates" "$dir/data"
    python3 -m venv "$dir/.venv"
    "$dir/.venv/bin/python" -m pip install -r requirements.txt
    install -m 600 main.py monitor.py proxmox_client.py database.py serve.py requirements.txt "$dir/"
    install -m 600 templates/{index.html,login.html,cluster.svg} "$dir/templates/"
    cd "$dir"
    if [[ ! -e .env ]]; then
        if grep -q '^user:proxsaver@pve:' /etc/pve/user.cfg; then
            echo 'Existing proxsaver account found. Restore its .env before installing.' >&2
            return 1
        fi
        pveum user add proxsaver@pve
        token=$(pveum user token add proxsaver@pve dashboard -privsep 1 --output-format json | python3 -c 'import json,sys; print(json.load(sys.stdin)["value"])')
        [[ -n "$token" ]]
        cat > .env <<EOF
PROXMOX_HOST=$host
PROXMOX_PORT=8006
PROXMOX_USER=proxsaver@pve
PROXMOX_TOKEN_NAME=dashboard
PROXMOX_TOKEN_VALUE=$token
PROXMOX_VERIFY_SSL=true
DASHBOARD_HOST=$ip
DASHBOARD_PORT=8000
DASHBOARD_AUTH=pam
PAM_USERS=root@pam
DRY_RUN=true
TZ=$(cat /etc/timezone 2>/dev/null || echo Europe/Vienna)
EOF
        if [[ ! -f /etc/pve/local/pveproxy-ssl.pem ]]; then
            echo 'PROXMOX_CA_FILE=/etc/pve/pve-root-ca.pem' >> .env
        fi
        pveum role add ProxSaverNodes -privs Sys.Audit
        pveum role add ProxSaverGuests -privs VM.Audit
        pveum acl modify /nodes -user proxsaver@pve -role ProxSaverNodes
        pveum acl modify /nodes -token 'proxsaver@pve!dashboard' -role ProxSaverNodes
        pveum acl modify /vms -user proxsaver@pve -role ProxSaverGuests
        pveum acl modify /vms -token 'proxsaver@pve!dashboard' -role ProxSaverGuests
    fi
    chmod 600 .env
    .venv/bin/python -c 'import main,serve; serve.certificate()'
    install -m 644 "$tmp/proxsaver.service" /etc/systemd/system/proxsaver.service
    systemctl daemon-reload
    systemctl enable proxsaver.service
    systemctl restart proxsaver.service
    sleep 2
    systemctl is-active --quiet proxsaver.service
    echo "ProxSaver running. Default URL https://$host:8000"
}
install_proxsaver
