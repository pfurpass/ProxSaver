import os
from proxmoxer import ProxmoxAPI


def flag(name, default):
    return {"true": True, "false": False}[os.getenv(name, default).strip().lower()]


class Client:
    def __init__(self):
        verify = flag("PROXMOX_VERIFY_SSL", "true")
        ca_file = os.getenv("PROXMOX_CA_FILE")
        self.api = ProxmoxAPI(
            os.environ["PROXMOX_HOST"], port=int(os.getenv("PROXMOX_PORT", "8006")),
            user=os.environ["PROXMOX_USER"], token_name=os.environ["PROXMOX_TOKEN_NAME"],
            token_value=os.environ["PROXMOX_TOKEN_VALUE"],
            verify_ssl=ca_file if verify and ca_file else verify, timeout=10)
        self.force = flag("STOP_FALLBACK", "false")
        self.timeout = int(os.getenv("SHUTDOWN_TIMEOUT", "120"))
        if self.timeout < 1:
            raise ValueError("SHUTDOWN_TIMEOUT")

    def inventory(self):
        rows = self.api.cluster.resources.get()
        nodes = [r["node"] for r in rows if r["type"] == "node" and r.get("status") == "online"]
        guests = {}
        self.warnings = []

        def include(row):
            if row.get("template") in (1, "1", True):
                return
            key = row["type"], int(row["vmid"])
            guests.setdefault(key, row)

        for row in rows:
            if row["type"] in ("qemu", "lxc"):
                include(row)
        # Cluster data can lag behind the local container list after a start.
        for node in nodes:
            try:
                containers = self.api.nodes(node).lxc.get()
            except Exception as exc:
                self.warnings.append(f"{node} · LXC-Abfrage fehlgeschlagen ({type(exc).__name__})")
                continue
            for row in containers:
                include(dict(row, node=node, type="lxc"))
        if not nodes:
            self.warnings.append("Keine Online-Nodes sichtbar. Sys.Audit auf /nodes prüfen.")
        if not any(kind == "lxc" for kind, _ in guests):
            self.warnings.append("Keine LXC sichtbar. Falls Container fehlen, VM.Audit für Benutzer und Token auf /vms prüfen.")
        return nodes, list(guests.values())

    def endpoint(self, guest):
        return self.api.nodes(guest["node"])(guest["type"])(guest["vmid"]).status

    def current(self, guest):
        s = self.endpoint(guest).current.get()
        status = s["status"]
        if s.get("qmpstatus") in ("paused", "suspended") or status in ("suspended", "paused"):
            status = "paused"
        elif s.get("qmpstatus") not in (None, "running", "stopped"):
            status = "unknown"
        identity = {k: guest[k] for k in ("node", "type", "vmid", "id", "name")}
        fields = ("name", "cpu", "mem", "maxmem", "uptime", "netin", "netout")
        return identity | {k: s[k] for k in fields if k in s} | {"status": status}

    def act(self, guest, action):
        params = dict(timeout=self.timeout, forceStop=int(self.force)) if action == "shutdown" else {}
        return self.endpoint(guest)(action).post(**params)

    def result(self, node, task):
        row = self.api.nodes(node).tasks(task).status.get()
        return row.get("exitstatus", "error") if row["status"] == "stopped" else None
