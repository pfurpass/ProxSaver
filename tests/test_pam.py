import os
import unittest
from unittest.mock import patch

from fastapi import HTTPException, Request, Response
from monitor import diagnostic


class LoginTest(unittest.TestCase):
    def setUp(self):
        with patch.dict(os.environ, PROXMOX_HOST="pve.invalid", PROXMOX_TOKEN_VALUE="test",
                        PROXMOX_USER="test@pve", PROXMOX_TOKEN_NAME="test", DASHBOARD_AUTH="pam"):
            import main
        self.app = main
        self.request = Request({"type":"http","scheme":"https","path":"/login",
                                "headers":[(b"x-proxsaver", b"1")]})
        self.app.attempts.clear()

    @patch("requests.post")
    def test_pam(self, post):
        with patch.object(self.app, "pam", True), patch.object(self.app, "allowed", {"root@pam"}), patch.dict(os.environ, PROXMOX_HOST="pve.invalid"):
            body = {"user":"root@pam","password":"test"}
            post.return_value.status_code = 200
            ticket = {"username":"root@pam","ticket":"PVE:root@pam:test"}
            post.return_value.json.return_value = {"data":dict(ticket, NeedTFA=1)}
            with self.assertRaises(HTTPException):
                self.app.login(self.request, Response(), body)
            with self.assertRaises(HTTPException):
                self.app.login(self.request, Response(), dict(body, user="other@pam"))
            post.return_value.json.return_value = {"data":ticket}
            response = Response()
            self.app.login(self.request,response,body)
            cookie = response.headers["set-cookie"]
            self.assertIn("HttpOnly",cookie)
            self.assertIn("Secure",cookie)
            req = Request({"type":"http","scheme":"https","path":"/api",
                           "headers":[(b"cookie",cookie.split(";")[0].encode()),(b"x-proxsaver",b"1")]})
            self.app.auth(req)
            self.app.logout(req, Response())
            with self.assertRaises(HTTPException):
                self.app.auth(req)

    def test_permission_hint(self):
        exc = Exception("private")
        exc.status_code = 403
        self.assertIn("VM.PowerMgmt",diagnostic(exc,"shutdown"))
        self.assertNotIn("private",diagnostic(exc,"shutdown"))
