"""Port of tests/test-manifest.sh: plugin and marketplace manifests."""
import os
import shutil
import subprocess
import unittest

from tests.py.helpers import REPO

PLUGIN = os.path.join(REPO, ".claude-plugin", "plugin.json")
MARKET = os.path.join(REPO, ".claude-plugin", "marketplace.json")

PLUGIN_STRINGS = [
    ('"name": "second-brain"', "plugin.json name"),
    ('"version"', "plugin.json version"),
    ('"userConfig"', "plugin.json userConfig"),
    ('"vault"', "plugin.json userConfig.vault"),
    ('"type": "directory"', "plugin.json vault type directory"),
    ('"required": true', "plugin.json vault required"),
    ('"default": "~/second-brain"', "plugin.json vault default"),
    ('"dependencies"', "plugin.json dependencies"),
    ('"name": "superpowers"', "plugin.json depends on superpowers"),
    ('"marketplace": "claude-plugins-official"', "plugin.json dependency marketplace"),
]
MARKET_STRINGS = [
    ('"allowCrossMarketplaceDependenciesOn": ["claude-plugins-official"]', "marketplace allows official deps"),
    ('"name": "azuky"', "marketplace.json name"),
    ('"name": "second-brain"', "marketplace.json plugin entry"),
    ('"source": "./"', "marketplace.json plugin source"),
]


def read(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


class ManifestTest(unittest.TestCase):
    def test_strings(self):
        for path, items in ((PLUGIN, PLUGIN_STRINGS), (MARKET, MARKET_STRINGS)):
            self.assertTrue(os.path.isfile(path), path)
            text = read(path)
            for s, label in items:
                with self.subTest(label):
                    self.assertIn(s, text)

    def test_plugin_validate(self):
        if not shutil.which("claude"):
            self.skipTest("claude not installed")
        # Non-strict: strict is enforced in check-content.sh once components exist.
        r = subprocess.run(["claude", "plugin", "validate", "."], cwd=REPO, capture_output=True)
        self.assertEqual(r.returncode, 0, "claude plugin validate .")


if __name__ == "__main__":
    unittest.main()
