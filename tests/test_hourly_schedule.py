"""Contract for all-nine-on-any-cron capture and serialized append-only writing."""
import re
from pathlib import Path
import unittest

from collector.collect import regions


ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "collect.yml"
TEST_WORKFLOW = ROOT / ".github" / "workflows" / "test.yml"

CRONS = ["7 * * * *", "17 * * * *", "27 * * * *",
         "37 * * * *", "47 * * * *", "57 * * * *"]


class HourlyScheduleContractTest(unittest.TestCase):
    def test_six_cron_opportunities_apply_to_all_nine_regions(self):
        content = WORKFLOW.read_text(encoding="utf-8")
        schedule_block = content.split("  schedule:", 1)[1].split("  workflow_dispatch:", 1)[0]
        entries = re.findall(r"- cron: '([^']+)'", schedule_block)
        self.assertEqual(entries, CRONS)
        self.assertEqual(len(regions()), 9)
        self.assertIn("default: all", content)
        self.assertIn("github.event.inputs.region || 'all'", content)
        self.assertIn('python -m collector.browser_collect --region "$REQUESTED_REGION"', content)
        self.assertNotIn("selected=group0", content)
        self.assertNotIn("selected=group1", content)
        self.assertNotIn("selected=group2", content)

    def test_global_writer_queue_does_not_drop_an_older_pending_region(self):
        content = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("group: dnf-price-history", content)
        self.assertIn("queue: max", content)
        self.assertIn("cancel-in-progress: false", content)

    def test_capture_uses_isolated_staging_and_reconciles_from_remote_head(self):
        content = WORKFLOW.read_text(encoding="utf-8")
        for item in ("dnf-gold-base", "dnf-gold-capture",
                     "git fetch --quiet origin main", "git reset --hard origin/main",
                     "python -m tools.merge_capture_staging", "git push origin HEAD:main",
                     "for attempt in 1 2 3"):
            self.assertIn(item, content)
        self.assertNotIn("git pull --rebase", content)
        self.assertIn('if git diff --cached --quiet; then', content)

    def test_collector_still_enforces_one_actual_quote_per_utc_hour(self):
        content = (ROOT / "collector" / "browser_collect.py").read_text(encoding="utf-8")
        self.assertIn('if captured_this_hour(region["id"], data_dir):', content)
        self.assertIn('save_sample(region["id"], sample, data_dir)', content)

    def test_data_pushes_do_not_retrigger_full_test_suite(self):
        content = TEST_WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("paths-ignore:", content)
        self.assertIn("'docs/data/**'", content)
        self.assertIn("  pull_request:", content)


if __name__ == "__main__":
    unittest.main()
