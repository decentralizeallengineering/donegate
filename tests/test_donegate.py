import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import donegate
HOOK = os.path.join(HERE, "..", "donegate.py")
FIX = os.path.join(HERE, "fixtures")


def run_hook(fixture, final, config=os.path.join(HERE, "..", "donegate.json"), **extra):
    event = {"transcript_path": os.path.join(FIX, fixture), "last_assistant_message": final}
    event.update(extra)
    env = dict(os.environ, DONEGATE_CONFIG=config)
    env.pop("DONEGATE_OFF", None)
    proc = subprocess.run([sys.executable, HOOK], input=json.dumps(event), capture_output=True,
                          text=True, timeout=20, env=env, cwd=HERE, check=False)
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout) if proc.stdout.strip() else None


class DonegateTests(unittest.TestCase):
    def test_blocks_claim_without_test_after_edit(self):
        out = run_hook("no_test.jsonl", "Fixed. The bug is done.")
        self.assertEqual(out["decision"], "block")
        self.assertIn("no test or check command ran", out["reason"])
        self.assertNotIn("systemMessage", out)

    def test_allows_claim_after_read_test_output(self):
        self.assertIsNone(run_hook("tested.jsonl", "Fixed, all 3 tests pass."))
        self.assertIsNone(run_hook("no_edit.jsonl", "It works out to 4."))

    def test_blocks_when_test_output_never_read(self):
        out = run_hook("unread.jsonl", "Fixed, tests are running.")
        self.assertEqual(out["decision"], "block")
        self.assertIn("never read", out["reason"])

    def test_unverified_line_is_the_way_out(self):
        final = "Fixed the parser.\nUNVERIFIED: the retry path because no network in this sandbox"
        self.assertIsNone(run_hook("no_test.jsonl", final))

    def test_long_message_passes_by_default(self):
        self.assertNotIn("word_limit", donegate.DEFAULTS)
        self.assertIsNone(run_hook("no_edit.jsonl", "word " * 150))

    def test_old_word_limit_still_blocks_once_and_names_its_replacement(self):
        long_final = "word " * 150
        with tempfile.TemporaryDirectory() as tmp:
            config = os.path.join(tmp, "donegate.json")
            with open(config, "w", encoding="utf-8") as fh:
                json.dump({"word_limit": 100}, fh)
            out = run_hook("tested.jsonl", long_final, config)
            self.assertEqual(out["decision"], "block")
            self.assertIn("shorten: details go to a file", out["reason"])
            self.assertIn("brevity_stop.py", out["systemMessage"])
            self.assertIsNone(run_hook("tested.jsonl", long_final, config, stop_hook_active=True))
        # a second, claim-based block is also suppressed on the retry stop
        self.assertIsNone(run_hook("no_test.jsonl", "Fixed. The bug is done.", stop_hook_active=True))

    def test_recorded_claude_code_stops(self):
        folder = os.path.join(FIX, "claude-code-2.1.357")
        for name, blocked in (("a_no_test", True), ("b_tested", False), ("c_unverified", False)):
            with open(os.path.join(folder, name + ".payload.json"), encoding="utf-8") as fh:
                event = json.load(fh)
            event["transcript_path"] = os.path.join(folder, event["transcript_path"])
            self.assertEqual(donegate.decide(event, donegate.load_config()) is not None, blocked, name)
            del event["last_assistant_message"]  # older versions: the text comes from the transcript
            self.assertEqual(donegate.decide(event, donegate.load_config()) is not None, blocked, name)


if __name__ == "__main__":
    unittest.main()
