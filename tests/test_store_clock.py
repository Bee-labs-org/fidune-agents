"""The scenario runner never reads the wall clock (2026-12-23): Store stamped `sent` with datetime.now, so the
running coach's `proposal-wednesday-works-line-only` (case_excludes "18:00") failed whenever the suite ran at HH:18 or
18:xx UTC (seen: sent 2026-12-23T15:18:58+00:00). Store takes the runner's pinned clock; the CLI keeps real time."""

from __future__ import annotations

import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fidune_agents import package, scenarios, state  # noqa: E402

COACH = ROOT / "agents" / "running-coach"


class StoreClock(unittest.TestCase):
    def test_a_store_with_a_clock_stamps_from_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            s = state.Store(tmp, clock=lambda: datetime(2026, 12, 7, 9, 0, tzinfo=timezone.utc))
            inst = s.new_instance("u", "a.b", "1.0.0", [])
            self.assertEqual(inst["created"], "2026-12-07T09:00:00+00:00")
            out = s.write_reply("a.b", "case-1", "hi", "human").read_text()
            self.assertIn('"at": "2026-12-07T09:00:00+00:00"', out)

    def test_without_a_clock_the_store_uses_real_time(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(state, "_now", return_value="2030-01-01T00:00:00+00:00"):
            self.assertEqual(state.Store(tmp).new_instance("u", "a.b", "1.0.0", [])["created"], "2030-01-01T00:00:00+00:00")

    def test_the_scenarios_pass_at_the_minute_that_failed(self):
        """The wall clock at 15:18:00 UTC (and in the 18:00 hour): every running-coach scenario still passes (the
        case sent to the creator carries the runner's time, not the wall clock's)."""
        pkg = package.load(COACH, pii=True)
        for wall in ("2026-12-23T15:18:00+00:00", "2026-12-23T18:00:30+00:00"):
            with mock.patch.object(state, "_now", return_value=wall):
                for r in scenarios.run_file(pkg):
                    self.assertTrue(r["passed"], (wall, r["id"], r["problems"]))


if __name__ == "__main__":
    unittest.main()
