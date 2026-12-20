![ProxSaver — Power management for Proxmox VE](docs/wordmark.svg)

[Explore the 3D rack](https://pfurpass.github.io/ProxSaver/) · [Try a night schedule](https://pfurpass.github.io/ProxSaver/#demo) · [Install](#install-on-a-proxmox-ve-node)

ProxSaver watches selected QEMU virtual machines and LXC containers. It can shut down an idle guest overnight, keep it running while your workstation is reachable, and start it again in the morning.

**New installations start in dry-run mode.** Monitoring is off for every guest until you enable it. Manual actions are also simulated in dry-run mode.

![Example schedule with a 30-minute idle timeout and a 06:00 wake-up](docs/night-shift.svg)

## Install on a Proxmox VE node

Run this command as root in the node shell. It downloads and executes [install.sh](install.sh) from the public `main` branch. Review the script before running it.

```bash
curl -fsSL https://raw.githubusercontent.com/pfurpass/ProxSaver/main/install.sh | bash
```

The installer requires Python 3.11 or later, systemd, curl, a resolvable IPv4 hostname and internet access. It creates a Python virtual environment, sets up a read-only Proxmox API token and starts the `proxsaver` service. Git is optional.

1. Open the HTTPS address printed by the installer, usually `https://<node-ip>:8000`.
2. Verify the certificate before entering your credentials. Sign in with `root@pam`.
3. In **Overview**, select **Rules** on a noncritical guest. Enable monitoring and set an idle period.
4. Check **Log** for simulated actions. Review the schedule and grace period before enabling live actions.

## Dashboard

- **Overview** shows running guests, average CPU usage and total memory use for the selected node. Drag the 3D rack or use the arrow keys to rotate it. Press Home to reset. Select a status to filter guests or press `/` to search.
- **Network** sums available inbound and outbound rates for running guests. Each node selection has its own history in the current browser tab. Up to six hours of samples survive a reload if session storage is enabled. Missing intervals appear as gaps.
- **Schedules** shows daily windows in the configured time zone. Orange marks eligible hours. A full orange bar means the rule can run all day. The white line marks the current time.
- **Log** lists checks, actions and errors across nodes. Log and chart timestamps use the browser’s local time.

## Grant power permissions

Dashboard sign-in and API permissions are separate. The scheduler uses `proxsaver@pve!dashboard`. Inventory requires `Sys.Audit` on `/nodes` and `VM.Audit` on `/vms`. A 403 during a power action can indicate missing `VM.PowerMgmt` permissions.

Create the power role once. Repeat the two ACL commands for each approved guest, replacing **101** with its VMID. Both the user and the privilege-separated token need access.

```bash
pveum role add ProxSaverPower -privs VM.PowerMgmt
pveum acl modify /vms/101 -user proxsaver@pve -role ProxSaverPower
pveum acl modify /vms/101 -token 'proxsaver@pve!dashboard' -role ProxSaverPower
```

**Check existing rules before granting permissions.** If live mode is already enabled, the next check may shut down an eligible guest. Keep essential infrastructure outside the list of approved guests.

## Configuration

Edit `/root/proxsaver/.env` and restart the service after changes. See [.env.example](.env.example) for available settings. The installer configures PAM and HTTPS directly on the node.

| Setting | Purpose |
| --- | --- |
| `DRY_RUN` | Set to `false` only after reviewing simulated actions. |
| `CHECK_SECONDS` | Polling interval in seconds. Default 60, minimum 5. The dashboard refreshes every five seconds. |
| `TZ` | Time zone for daily schedules, such as `Europe/Vienna`. |
| `PAM_USERS` | Comma-separated list of allowed PAM accounts. All share the scheduler token’s permissions. |
| `PROXMOX_CA_FILE` | CA certificate used to verify the Proxmox API connection. |
| `STOP_FALLBACK` | Enables a forced stop after `SHUTDOWN_TIMEOUT` seconds. This can cause data loss. Disabled by default. |
| `WEBHOOK_URL` | Optional notification endpoint for successful shutdown and suspend tasks. |
| `WEBHOOK_KIND` | Choose `json`, `discord` or `telegram`. Telegram also needs `TELEGRAM_CHAT_ID` and the complete sendMessage URL. |

### Authentication and HTTPS

Proxmox validates the password through its ticket API. You can supply a one-time code. Sign-ins requiring an additional challenge such as WebAuthn are rejected. Local sessions expire after 30 minutes or when you select **Sign out**.

ProxSaver reads the certificate and key from `/etc/pve/local/pveproxy-ssl.{pem,key}` or falls back to `pve-ssl.{pem,key}`. With a custom certificate, the node’s fully qualified hostname must match the certificate. If you use the cluster CA, obtain the public certificate `/etc/pve/pve-root-ca.pem` over a trusted channel and verify it before importing it. Keep private keys on the host.

### How idle detection works

The CPU check uses a time-weighted average. Traffic is the change in combined network counters per second in KiB/s. Every enabled check must indicate inactivity. Leave a threshold blank to disable it. An optional IP check uses ping or a TCP connection when a port is set. Network outages can make a workstation appear offline.

A daily window may cross midnight. Measurements continue outside the window. The startup grace period follows guest uptime. API failures, counter resets and long sampling gaps reset the measurement window. The countdown shows the earliest possible action.

Automatic wake-up applies to guests successfully suspended or shut down by a scheduled rule. Saving a rule or manually controlling a guest through ProxSaver cancels a pending wake-up. Some LXC versions report suspended guests as running. Use **Resume** for externally paused containers.

## Updates and troubleshooting

Run the installation command again to update. Stop any manually launched instance first. Run only one scheduler. Updates preserve `.env` and `data/`, including any existing live-mode setting. To migrate an older installation to PAM, set `DASHBOARD_AUTH=pam` and `PAM_USERS=root@pam`. If the service account already exists but its configuration is missing, restore the original `.env` first.

```bash
systemctl restart proxsaver
systemctl status proxsaver
journalctl -u proxsaver -n 50
```

SQLite stores rules, pending tasks, scheduled wake-ups and the latest 50,000 log entries in `data/proxsaver.db`. Keep that file and your credentials out of Git.

## Development

After installing the dependencies in a virtual environment, run the test suite with `python -m unittest discover -s tests -v`.

## Project website

The [project website](https://pfurpass.github.io/ProxSaver/) is static. Open `docs/index.html` in a browser to preview the 3D model and simulator locally. Both run without an API token or a connection to Proxmox. To publish changes, copy `docs/index.html`, `docs/site/` and `docs/.nojekyll` to the root of the `gh-pages` branch. The dashboard and installer are independent of the website.

[MIT License](LICENSE)
