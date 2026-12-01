"""Tests for the phone receiving station (tools/phone_station.py) and its endpoints in tools/app_server.py.
    python tools/pyenv.py run -m unittest tools.test_phone_station"""
import json
import os
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import app_server as ap  # noqa: E402
import phone_station as ps  # noqa: E402


class StationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        ap.TOKEN_FILE = os.path.join(cls.tmp, "tok")
        cls.srv = ap.serve(0)
        cls.port = cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.tok = ap.token()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def call(self, path, body=None, tok=None):
        rq = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=None if body is None else json.dumps(body).encode(),
                                    headers={"Authorization": "Bearer " + (tok or self.tok), "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(rq, timeout=40) as r:
                return r.status, json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read().decode() or "{}")

    def test_no_token_no_access(self):
        self.assertEqual(self.call("/api/phone/poll?wait=0", tok="wrong")[0], 403)
        self.assertEqual(self.call("/api/bridge", {"action": "app_status"}, tok="wrong")[0], 403)

    def test_enqueue_poll_result_roundtrip(self):
        self.call("/api/phone/poll?wait=0")  # flush leftovers
        code, r = self.call("/api/phone/enqueue", {"action": "heal"})
        self.assertEqual(code, 200)
        cid = r["id"]
        code, p = self.call("/api/phone/poll?wait=2")
        self.assertEqual([c["action"] for c in p["cmds"] if c["id"] == cid], ["heal"])
        self.assertEqual(self.call("/api/phone/poll?wait=0")[1]["cmds"], [], "a command is delivered once")
        self.assertTrue(self.call("/api/phone/result", {"id": cid, "ok": True, "detail": "started"})[1]["ok"])
        st = self.call("/api/phone/station")[1]
        self.assertTrue(st["alive"])
        self.assertEqual(st["recent"][-1]["detail"], "started")

    def test_poll_wakes_when_a_command_arrives(self):
        self.call("/api/phone/poll?wait=0")
        threading.Timer(0.5, lambda: ps.enqueue("status")).start()
        t0 = time.time()
        p = self.call("/api/phone/poll?wait=10")[1]
        self.assertTrue(any(c["action"] == "status" for c in p["cmds"]))
        self.assertLess(time.time() - t0, 5)

    def test_unknown_actions_are_refused_and_nothing_reaches_a_shell(self):
        self.assertEqual(self.call("/api/phone/enqueue", {"action": "rm -rf /"})[0], 400)
        self.assertEqual(self.call("/api/bridge", {"action": "powershell calc"})[0], 400)
        for cmd in ps.BRIDGE_ACTIONS.values():
            self.assertFalse(any("{" in a for a in cmd), "fixed argument lists only, no placeholders")

    def test_bridge_action_runs_the_fixed_command(self):
        old = dict(ps.BRIDGE_ACTIONS)
        ps.BRIDGE_ACTIONS["app_status"] = [sys.executable, "-c", "print('fine')"]
        try:
            code, r = self.call("/api/bridge", {"action": "app_status"})
        finally:
            ps.BRIDGE_ACTIONS.clear()
            ps.BRIDGE_ACTIONS.update(old)
        self.assertEqual(code, 200)
        self.assertTrue(r["ok"])
        self.assertIn("fine", r["detail"])


if __name__ == "__main__":
    unittest.main()
