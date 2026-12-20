import tempfile
import unittest
from datetime import datetime, timezone
from unittest.mock import Mock, patch

from database import Database
from monitor import Monitor, window


class Checks(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Database(tmp.name + "/test.db")
        self.api = Mock(timeout=120)
        self.notify = Mock()
        self.m = Monitor(self.db, self.api, True, 60, timezone.utc, self.notify)
        self.g = dict(id="qemu/101", type="qemu", name="web", vmid=101, node="pve",
                      status="running", cpu=.01, netin=1, netout=1, uptime=1000)
        self.key = self.g["id"]
        self.r = dict(name="web", enabled=True, action="shutdown", cpu=5, traffic=10,
                      minutes=2, grace=1, ip="", port=None, night=False, wake=False,
                      begin="23:00", end="06:00")
        self.api.inventory.return_value = (["pve"], [self.g])
        self.api.current.side_effect = lambda guest: guest.copy()
        self.api.act.return_value = "UPID"
        self.api.result.return_value = "OK"
        self.base = datetime(2026, 1, 1, tzinfo=timezone.utc).timestamp()

    def tick(self, *minutes):
        for minute in minutes:
            self.g["uptime"] = 1000 + minute*60
            with patch("time.time", return_value=self.base + minute*60):
                self.m.tick()
            self.assertFalse(self.m.snapshot["error"])
            self.assertNotEqual(self.m.snapshot["guests"][0]["status"], "unknown")

    def test_opt_in_and_dry(self):
        self.tick(0, 1, 2)
        self.assertFalse(self.db.events(999))
        self.m.save(self.key, self.r)
        self.tick(3, 4, 5)
        self.m.manual(self.key, "shutdown")
        self.api.act.assert_not_called()
        self.assertEqual(sum("DRY-RUN" in m for _, _, m in self.db.events(999)), 2)

    def test_night_and_wake(self):
        self.m.dry = False
        self.m.save(self.key, self.r | dict(night=True, wake=True))
        self.tick(0, 1, 2)
        self.assertEqual(self.api.act.call_args.args[1], "shutdown")
        self.notify.assert_not_called()
        self.g["status"] = "stopped"
        self.tick(3, 359)
        self.notify.assert_called_once()
        self.api.act.assert_called_once()
        self.tick(360)
        self.assertEqual(self.api.act.call_args.args[1], "start")

    def test_no_wake_manual_stop(self):
        self.m.dry = False
        self.m.save(self.key, self.r | dict(night=True, wake=True))
        self.g["status"] = "stopped"
        self.tick(0, 360)
        self.api.act.assert_not_called()

    def test_activity(self):
        self.m.dry = False
        self.m.save(self.key, self.r)
        self.tick(0)
        self.g["netin"] += 1000000
        self.tick(1)
        self.g["cpu"] = .9
        self.tick(2)
        self.g["cpu"] = .01
        self.tick(3)
        self.api.act.assert_not_called()
        self.tick(4)
        self.api.act.assert_called_once()

    @patch("monitor.reachable", return_value=True)
    def test_ping(self, ping):
        self.m.dry = False
        self.m.save(self.key, self.r | dict(ip="192.0.2.1"))
        self.tick(0, 1, 2, 3)
        self.api.act.assert_not_called()
        ping.assert_called_with("192.0.2.1", None)

    def test_grace(self):
        self.m.dry = False
        self.m.save(self.key, self.r | dict(grace=20))
        self.tick(0, 1, 2, 3)
        self.api.act.assert_not_called()
        self.tick(4)
        self.api.act.assert_called_once()

    def test_failure_and_counter_reset(self):
        self.m.dry = False
        self.m.save(self.key, self.r)
        self.tick(0, 1)
        self.api.inventory.side_effect = TimeoutError
        self.m.tick()
        self.assertTrue(self.m.snapshot["error"])
        self.api.inventory.side_effect = None
        self.tick(2, 3)
        self.g["netin"] = 0
        self.tick(4, 5)
        self.api.act.assert_not_called()
        self.tick(6)
        self.api.act.assert_called_once()

    def test_window(self):
        for hour, expected in [(0, True), (6, False), (22, False), (23, True)]:
            active, _ = window(datetime(2026, 1, 1, hour), self.r | dict(night=True))
            self.assertEqual(active, expected)

    def test_failed_task(self):
        self.m.dry = False
        self.api.result.return_value = "failed"
        self.m.save(self.key, self.r | dict(night=True, wake=True))
        self.tick(0, 1, 2, 3)
        self.notify.assert_not_called()
        self.assertFalse(self.db.wakeups())
        self.assertFalse(self.db.tasks())

    def test_lxc_pause_resume(self):
        self.m.dry = False
        self.key = "lxc/101"
        self.g.update(type="lxc", id=self.key)
        self.m.save(self.key, self.r | dict(action="suspend", night=True, wake=True))
        self.tick(0, 1, 2, 3, 4)
        self.assertEqual(self.m.snapshot["guests"][0]["status"], "paused")
        self.tick(360, 361)
        self.assertEqual(self.api.act.call_args.args[1], "resume")
        self.assertFalse(self.db.frozen())

    def test_reused_id(self):
        self.m.dry = False
        self.m.save(self.key, self.r)
        self.g["name"] = "router"
        self.tick(0, 1, 2)
        self.api.act.assert_not_called()
