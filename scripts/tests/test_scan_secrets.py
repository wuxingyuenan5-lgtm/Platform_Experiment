"""Exercise real Git index and object reads without a remote or push."""

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ZERO = "0" * 40
VALUE = "Ab7xT" + "r01B2CdefGZ9hy1K3LmN8Ow"


class GitPrivacyTest(unittest.TestCase):
    def setUp(self):
        self.repo = Path(tempfile.mkdtemp(prefix="platform-git-check-"))
        self.git("init", "-q", "--object-format=sha1")
        (self.repo / "scripts").mkdir()
        shutil.copyfile(ROOT / "scripts/scan-secrets.py", self.repo / "scripts/scan-secrets.py")

    def git(self, *args):
        return subprocess.check_output(
            ["git", "-c", "user.name=fixture", "-c", "user.email=fixture@example.invalid", *args],
            cwd=self.repo,
            text=True,
        ).strip()

    def stage(self, path, text):
        file = self.repo / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf-8")
        self.git("add", "--", path)
        return file

    def commit_object(self, parent=None):
        parents = ["-p", parent] if parent else []
        return self.git("commit-tree", self.git("write-tree"), *parents, "-m", "fixture")

    def check_scan(self, allowed, tip=None, base=ZERO, remote="origin"):
        args = ["--staged"] if not tip else ["--push", remote]
        result = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", "scripts/scan-secrets.py", *args],
            cwd=self.repo,
            input=f"refs/heads/main {tip} refs/heads/main {base}\n" if tip else "",
            capture_output=True,
            encoding="utf-8",
            check=False,
        )
        self.assertNotIn(VALUE, result.stdout + result.stderr)
        self.assertEqual(result.returncode, 0 if allowed else 1, result.stdout + result.stderr)
        return result.stdout

    def test_staged_bytes_and_safe_public_config(self):
        file = self.stage("platform-web/.env.production", "VITE_API_KEY=" + VALUE)
        file.write_text("VITE_TITLE=platform")
        self.assertIn("high_entropy", self.check_scan(False))
        self.git("add", "--", "platform-web/.env.production")
        file.write_text("VITE_API_KEY=" + VALUE)
        self.stage("tests/fixture.py", 'api_secret = "example-placeholder"')
        self.stage("platform-web/src/locales/lang/zh-CN/account.json", '{"title":"Account"}')
        self.stage("src/config.ts", "const password = process.env.PLATFORM_BROWSER_PASSWORD")
        self.check_scan(True)

    def test_private_paths_and_account_exports(self):
        for name in (
            "data/orders.csv",
            "backup/ledger.sql",
            "holdings.db",
            "accounts.json",
            ".env",
        ):
            self.stage(name, "fixture")
        findings = self.check_scan(False)
        for name in ("orders.csv", "ledger.sql", "holdings.db", "accounts.json", ".env"):
            self.assertIn(name, findings)

    def test_removed_credential_and_remote_baselines(self):
        self.stage("code.py", "pass")
        base = self.commit_object()
        self.stage("settings.json", '{"apiKey":"' + VALUE + '"}')
        leaked = self.commit_object(base)
        self.git("update-index", "--force-remove", "settings.json")
        clean = self.commit_object(leaked)
        self.git("update-ref", "refs/remotes/origin/main", leaked)
        self.assertIn("settings.json", self.check_scan(False, clean, base))
        self.check_scan(True, clean, leaked)
        self.check_scan(True, clean)
        self.check_scan(False, clean, remote="new-target")
        self.check_scan(True, ZERO, leaked)
        self.assertIn("baseline", self.check_scan(False, clean, "f" * 40))

    def test_unchanged_prior_history_does_not_block_code(self):
        self.stage("legacy.sqlite", "fixture")
        base = self.commit_object()
        self.stage("code.py", "pass")
        self.check_scan(True, self.commit_object(base), base)
