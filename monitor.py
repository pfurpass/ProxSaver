import errno
import socket
import subprocess
import threading
import time
from datetime import datetime, timedelta


def diagnostic(exc, operation):
    code = getattr(exc, "status_code", None)
    if not isinstance(code, int):
        return f"{operation} · {type(exc).__name__}"
    hint = {401: "Check API token", 403: "Check permissions for both user and token",
            404: "Guest or task not found", 500: "Check Proxmox task log"}.get(code, "API request failed")
    if code == 403 and operation in ("shutdown", "suspend", "start", "resume"):
        hint = "VM.PowerMgmt required for both user and token"
    return f"{operation} · HTTP {code} · {hint}"


def reachable(ip, port):
    if port:
        try:
            with socket.create_connection((ip, port), timeout=2):
                return True
        except OSError as exc:
            if exc.errno in (errno.ETIMEDOUT, errno.ECONNREFUSED) or isinstance(exc, TimeoutError):
                return False
            raise
    result = subprocess.run(["ping", "-n", "-c", "1", "-W", "2", ip],
                            capture_output=True, timeout=4)
    if result.returncode not in (0, 1):
        raise RuntimeError("ping")
    return result.returncode == 0


def window(now, rule):
    if not rule["night"]:
        return True, None
    start, end = rule["begin"], rule["end"]
    clock = now.strftime("%H:%M")
    active = start <= clock < end if start < end else clock >= start or clock < end
    h, m = map(int, end.split(":"))
    due = (now + timedelta(days=int(clock >= end))).replace(hour=h, minute=m, second=0, microsecond=0)
    return active, int(due.timestamp()) if active and rule["wake"] else None


class Monitor:
    def __init__(self, db, client, dry, interval, zone, notify):
        self.db, self.client, self.dry = db, client, dry
        self.interval, self.zone, self.notify = interval, zone, notify
        self.lock = threading.RLock()
        self.samples, self.activity = {}, {}
        self.snapshot = dict(nodes=[], guests=[], updated=None, error="Warte auf erste Abfrage")

    def save(self, key, rule):
        with self.lock:
            if key in self.db.tasks():
                raise ValueError("Aktion läuft")
            self.db.save(key, rule)
            self.samples.pop(key, None)
            self.db.log(f"{key} Regel gespeichert, Messfenster zurückgesetzt")

    def command(self, key, g, action, due=None):
        self.samples.pop(key, None)
        if self.dry:
            self.db.log(f"{key} DRY-RUN · würde {action} ausführen")
            return
        try:
            task = self.client.act(g, action)
        except Exception as exc:
            if getattr(exc, "status_code", None) == 403:
                raise PermissionError(diagnostic(exc, action)) from exc
            raise
        self.db.task(key, [g["node"], task, action, due, g["name"], time.time()])
        self.db.log(f"{key} {action} beauftragt")

    def manual(self, key, action):
        with self.lock:
            g = next((r for r in self.snapshot["guests"] if r["id"] == key), None)
            if not g or self.snapshot["error"] or key in self.db.tasks():
                raise ValueError("Kein aktueller Status oder Aktion läuft")
            fresh = self.client.current(g)
            if fresh["name"] != g["name"]:
                raise ValueError("Gast geändert")
            if action == "start" and (fresh["status"] == "paused" or (g["status"] == "paused" and fresh["status"] == "running")):
                action = "resume"
            expected = {"start": "stopped", "resume": "paused"}.get(action, "running")
            if fresh["status"] != expected and not (
                    action == "resume" and g["type"] == "lxc" and fresh["status"] == "running"):
                raise ValueError("Status passt nicht zur Aktion")
            self.command(key, fresh, action)
            if not self.dry:
                self.db.schedule(key)

    def finish(self, key, task, g, now):
        node, upid, action, due, name, sent = task
        result = self.client.result(node, upid)
        if result is None and now - sent < self.client.timeout + 600:
            return "Aktion läuft"
        success = result == "OK" and name == g["name"]
        message = f"{key} {action} " + ("erfolgreich" if success else "Fehler oder Zeitüberschreitung")
        self.db.log(message)
        if success:
            if g["type"] == "lxc":
                if action == "suspend":
                    self.db.freeze(key, name, now - g.get("uptime", 0))
                else:
                    self.db.freeze(key)
            self.db.schedule(key, due, "paused" if action == "suspend" else "stopped")
        self.db.task(key, None)
        if success and action in ("shutdown", "suspend"):
            self.notify(message)
        return message

    def evaluate(self, g, r, wake, task, now):
        key = g["id"]
        if task:
            return self.finish(key, task, g, now)
        if r and r["name"] != g["name"]:
            self.samples.pop(key, None)
            return "Name geändert · Regel gesperrt"
        enabled = r and r["enabled"]
        local = datetime.fromtimestamp(now, self.zone)
        active, due = window(local, r) if enabled else (False, None)
        if wake and enabled:
            target, state = wake
            if g["status"] == state:
                if now >= target and not active:
                    self.command(key, g, "resume" if state == "paused" else "start")
                    return "Morgenstart"
                return "Morgenstart geplant"
            if g["status"] in ("running", "paused", "stopped"):
                self.db.schedule(key)
        if g["status"] != "running":
            self.samples.pop(key, None)
            return g["status"]
        data = (now, g["uptime"], g["netin"], g["netout"], g["cpu"] * 100)
        history = self.samples.setdefault(key, [])
        if history:
            prev = history[-1]
            dt = now - prev[0]
            if (not 0 < dt <= self.interval * 1.6 or data[1] < prev[1]
                    or abs(data[1] - prev[1] - dt) > 10
                    or data[2] < prev[2] or data[3] < prev[3]):
                history.clear()
            else:
                g["rate"] = (data[2] + data[3] - prev[2] - prev[3]) / dt / 1024
        if not enabled:
            history[:] = [data]
            return "Aus"
        if r["ip"] and reachable(r["ip"], r["port"]):
            history[:] = [data]
            self.activity[key] = now
            return "Arbeitsplatz erreichbar"
        history.append(data)
        duration = r["minutes"] * 60
        while len(history) > 1 and history[1][0] <= now - duration:
            history.pop(0)
        elapsed = now - history[0][0]
        if elapsed:
            avg = sum(b[4] * (b[0]-a[0]) for a, b in zip(history, history[1:])) / elapsed
            rate = (data[2]+data[3]-history[0][2]-history[0][3]) / elapsed / 1024
            if ((r["cpu"] is not None and avg >= r["cpu"]) or
                    (r["traffic"] is not None and rate >= r["traffic"])):
                self.activity[key] = now
                history[:] = [data]
                return f"Aktiv · Ø {avg:.1f}% · {rate:.1f} KiB/s"
        if not active:
            return "Außerhalb Zeitfenster"
        wait = max(duration - elapsed, 60*r["grace"] - g["uptime"])
        if wait > 0:
            g["deadline"] = now + wait
            return "Messung / Karenz"
        self.command(key, g, r["action"], due)
        return "Leerlauf · " + ("simuliert" if self.dry else "beauftragt")

    def tick(self):
        with self.lock:
            try:
                nodes, guests = self.client.inventory()
                rules, wakes, tasks = self.db.rules(), self.db.wakeups(), self.db.tasks()
                frozen = self.db.frozen()
                rows = []
                for item in guests:
                    key = f'{item["type"]}/{item["vmid"]}'
                    g = dict(item, id=key, name=item.get("name") or key)
                    operation = "Guest status"
                    try:
                        if g["node"] not in nodes:
                            raise ConnectionError()
                        g = self.client.current(g)
                        if key in frozen:
                            name, boot = frozen[key]
                            if g["status"] == "running" and g["name"] == name and abs(
                                    time.time() - g["uptime"] - boot) < 15:
                                g["status"] = "paused"
                            elif g["status"] != "paused":
                                self.db.freeze(key)
                        operation = "Task status" if key in tasks else "Rule check"
                        g["reason"] = self.evaluate(g, rules.get(key), wakes.get(key),
                                                    tasks.get(key), time.time())
                    except Exception as exc:
                        self.samples.pop(key, None)
                        if isinstance(exc, PermissionError) and getattr(exc.__cause__, "status_code", None) == 403:
                            g["reason"] = "Error · " + str(exc)
                        else:
                            g.update(status="unknown", reason="Error · " + diagnostic(exc, operation))
                    g["last"] = self.activity.get(key)
                    if rules.get(key, {}).get("enabled") or key in tasks or g["status"] == "unknown" or g["reason"].startswith("Error"):
                        self.db.log(f'{key} {g["reason"]}')
                    rows.append(g)
                for key in self.samples.keys() - {g["id"] for g in rows}:
                    self.samples.pop(key)
                self.snapshot = dict(nodes=nodes, guests=rows, updated=time.time(), error=None)
            except Exception as exc:
                self.samples.clear()
                self.snapshot = dict(self.snapshot, error="Error · " + diagnostic(exc, "Inventory"))
                self.db.log(self.snapshot["error"])
