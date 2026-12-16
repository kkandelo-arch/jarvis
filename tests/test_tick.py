import os
import sys
import unittest
from datetime import datetime

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "ci"))
import run_guard as g  # noqa: E402
import tick as t  # noqa: E402


def at(s):
    return datetime.fromisoformat(s).replace(tzinfo=g.KST)


def r(created, event="schedule", status="completed"):
    return {"createdAt": created, "event": event, "status": status}


DAILY = t.POLICY["daily"]


class TickTest(unittest.TestCase):
    def test_policy_keys(self):
        self.assertEqual(set(t.POLICY), set(g.DECIDERS))

    def test_window(self):
        self.assertFalse(t.plan(at("2026-12-17T07:59"), True, [], DAILY)[0])
        self.assertTrue(t.plan(at("2026-12-17T08:00"), True, [], DAILY)[0])
        self.assertTrue(t.plan(at("2026-12-17T13:00"), True, [], DAILY)[0])
        self.assertFalse(t.plan(at("2026-12-17T13:01"), True, [], DAILY)[0])

    def test_guard_skip(self):
        self.assertFalse(t.plan(at("2026-12-17T09:00"), False, [], DAILY)[0])

    def test_active_run(self):
        for st in ("queued", "in_progress", "waiting"):
            self.assertFalse(t.plan(at("2026-12-17T09:00"), True, [r("2026-12-16T15:00:00Z", status=st)], DAILY)[0])

    def test_gap(self):
        last = [r("2026-12-16T23:30:00Z")]  # 12-17 08:30 KST
        self.assertFalse(t.plan(at("2026-12-17T09:29"), True, last, DAILY)[0])
        self.assertTrue(t.plan(at("2026-12-17T09:30"), True, last, DAILY)[0])

    def test_cap(self):
        rs = [r("2026-12-16T23:00:00Z", "workflow_dispatch"),
              r("2026-12-17T00:00:00Z", "workflow_dispatch"),
              r("2026-12-17T01:00:00Z", "workflow_dispatch")]  # 08·09·10시 KST
        self.assertTrue(t.plan(at("2026-12-17T12:00"), True, rs, DAILY)[0])
        rs.append(r("2026-12-17T02:00:00Z", "workflow_dispatch"))  # 11시 KST
        self.assertFalse(t.plan(at("2026-12-17T12:30"), True, rs, DAILY)[0])
        old = [r(f"2026-12-16T0{h}:00:00Z", "workflow_dispatch") for h in (1, 2, 3, 4)]
        self.assertTrue(t.plan(at("2026-12-17T09:00"), True, old, DAILY)[0])

    def test_schedule_runs_not_counted_for_cap(self):
        rs = [r("2026-12-16T23:00:00Z")] + [r(f"2026-12-17T0{h}:00:00Z") for h in (0, 1, 2)]
        self.assertTrue(t.plan(at("2026-12-17T12:00"), True, rs, DAILY)[0])

    def test_health(self):
        early = [r("2026-12-16T21:24:00Z")]  # 12-17 06:24 KST, 전날 몫 지연 run
        self.assertTrue(t.plan_health(at("2026-12-17T11:10"), True, early)[0])
        self.assertFalse(t.plan_health(at("2026-12-17T11:10"), True, [r("2026-12-17T02:06:00Z")])[0])
        self.assertFalse(t.plan_health(at("2026-12-17T11:10"), False, early)[0])
        self.assertFalse(t.plan_health(at("2026-12-17T10:59"), True, early)[0])


if __name__ == "__main__":
    unittest.main()