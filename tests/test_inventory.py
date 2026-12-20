import unittest
from unittest.mock import Mock

from proxmox_client import Client


class Inventory(unittest.TestCase):
    def setUp(self):
        self.client = Client.__new__(Client)
        self.client.api = Mock()
        self.rows = [{"node": "pve", "type": "node", "status": "online"}]
        self.client.api.cluster.resources.get.return_value = self.rows
        self.local = self.client.api.nodes.return_value.lxc.get

    def test_new_container(self):
        self.local.return_value = [{"vmid": 101, "template": "0", "status": "running"},
                                   {"vmid": 102, "template": "1"}]
        nodes, guests = self.client.inventory()
        self.assertEqual(nodes, ["pve"])
        self.assertEqual([(g["type"], g["node"], g["vmid"]) for g in guests],
                         [("lxc", "pve", 101)])

    def test_duplicate_and_failure(self):
        self.rows.append(dict(vmid=101, type="lxc", node="pve"))
        self.local.return_value = [dict(vmid="101")]
        self.assertEqual(len(self.client.inventory()[1]), 1)
        self.local.side_effect = TimeoutError
        self.assertEqual(len(self.client.inventory()[1]), 1)
        self.assertTrue(self.client.warnings)

    def test_missing_permissions_hint(self):
        self.local.return_value = []
        self.assertFalse(self.client.inventory()[1])
        self.assertIn("VM.Audit", self.client.warnings[0])
