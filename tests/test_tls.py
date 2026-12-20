import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from serve import certificate


@patch.dict(os.environ, {}, clear=True)
class Certificates(unittest.TestCase):
    def test_node_certificate_and_override(self):
        with TemporaryDirectory() as d:
            base = Path(d)
            with self.assertRaises(FileNotFoundError):
                certificate(base)
            for name in ("pve-ssl", "pveproxy-ssl"):
                cert, key = base / (name + ".pem"), base / (name + ".key")
                cert.touch()
                with self.assertRaises(FileNotFoundError):
                    certificate(base)
                key.touch()
                self.assertEqual(certificate(base), (cert, key))
            os.environ["DASHBOARD_CERT"] = str(base / "pve-ssl.pem")
            with self.assertRaises(ValueError):
                certificate(base)
            os.environ["DASHBOARD_KEY"] = str(base / "pve-ssl.key")
            self.assertEqual(certificate(base)[0], base / "pve-ssl.pem")
