"""Local acceptance with synthetic Web bytes, service replies and migration status."""

import json
import unittest
from unittest.mock import patch

from scripts import local_release as release


class ReleaseTest(unittest.TestCase):
    def setUp(self):
        version = (release.ROOT / "VERSION").read_text().strip()
        self.web = {
            "index.html": b'<script src="/assets/entry/index-abcd.js"></script>',
            "_app.config.js": b"config",
            "assets/entry/index-abcd.js": b"current",
        }
        self.marker = {
            "release": "fixture",
            "version": version,
            "webEntrySha256": release.entry_hash(self.web.__getitem__),
            "webSourceSha256": "source",
        }
        self.db = {"migrationPending": False}
        self.monitors = {
            field: {"status": "healthy", "lastSuccessAt": "2026-12-24T01:00:00Z"}
            for field in ("watchdog", *release.MONITORS)
        }
        self.audit = {
            "checkedAt": "2026-12-24T01:00:00Z",
            "monitorStale": False,
            "summary": {"healthy": 2, "info": 1, "warning": 0, "error": 0},
            "issueCount": 0,
        }
        self.services = {
            (4373, "api/v1/system/info"): {
                "service": "platform-api",
                "version": version,
                "apiVersion": "v1",
            },
            (8000, "health"): {"service": "platform-api", "status": "ok"},
            (8100, "status"): {
                "service": "execution-runtime",
                "version": version,
                "status": "available",
            },
            (8000, "health/monitors"): self.monitors,
            (4373, "api/v1/risk/data-audit?summary_only=true"): self.audit,
        }

    def verify(self):
        def read(port, path):
            if port == 4373 and path in self.web:
                return self.web[path]
            payload = self.services[(port, path)]
            if payload is None:
                raise TimeoutError
            return json.dumps(payload).encode()

        with (
            patch.object(release, "read_local", read),
            patch.object(release, "MARKER") as marker,
            patch.object(release, "source_hash", return_value="source"),
            patch.object(release, "migrations", return_value=self.db),
        ):
            marker.read_text.return_value = json.dumps(self.marker)
            return release.verify()

    def test_same_version_cannot_hide_changed_source_or_wrong_javascript(self):
        self.assertEqual(self.verify()["engineering"], "verified")
        self.web["assets/entry/index-abcd.js"] = b"previous"
        self.assertFalse(self.verify()["matched"]["webEntry"])
        self.web["assets/entry/index-abcd.js"] = b"current"
        self.marker["webSourceSha256"] = "other"
        self.assertFalse(self.verify()["matched"]["webSource"])
        self.assertEqual(self.verify()["engineering"], "failed")

    def test_service_version_and_migration_are_independent(self):
        self.services[8100, "status"]["version"] = "older"
        self.assertFalse(self.verify()["matched"]["versions"])
        self.assertTrue(self.verify()["services"]["runtime"])
        self.services[8000, "health"] = None
        self.assertFalse(self.verify()["services"]["api"])
        self.assertEqual(self.verify()["data"]["status"], "ready")

    def test_pending_migration_blocks_engineering_acceptance(self):
        self.db["migrationPending"] = True
        self.assertEqual(self.verify()["engineering"], "failed")

    def test_missing_disabled_and_degraded_monitors(self):
        self.monitors["crossExit"] = {"status": "disabled"}
        self.assertEqual(self.verify()["monitors"]["status"], "ready")
        self.monitors.pop("accountSync")
        self.monitors["dataAudit"] = {"status": "degraded"}
        report = self.verify()
        self.assertEqual(report["monitors"]["status"], "attention")
        self.assertEqual(report["monitors"]["jobs"]["accountSync"], "missing")
        self.assertEqual(report["monitors"]["jobs"]["dataAudit"], "degraded")
        self.assertEqual(report["engineering"], "verified")

    def test_data_attention_stale_and_unknown_are_not_build_failures(self):
        self.audit["summary"]["warning"] = 1
        self.assertEqual(self.verify()["data"]["status"], "attention")
        self.audit["monitorStale"] = True
        self.assertEqual(self.verify()["data"]["status"], "stale")
        self.services[4373, "api/v1/risk/data-audit?summary_only=true"] = None
        report = self.verify()
        self.assertEqual(report["data"]["status"], "unknown")
        self.assertEqual(report["engineering"], "verified")
