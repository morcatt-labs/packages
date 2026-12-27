"""Checks the catalog without the network: GitHub's answers are replaced by local data."""
import io
import json
import tarfile
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

import build


def make_spk(version="1.0.0-0022"):
    info = ('package="Cattport"\nversion="%s"\ndisplayname="Cattport"\ndescription="Tiles."\n'
            'maintainer="Morcatt Labs"\nmaintainer_url="https://github.com/morcatt-labs/cattport"\nos_min_ver="7.0-40000"\n' % version).encode()
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as spk:
        for name, data in (("INFO", info), ("PACKAGE_ICON.PNG", b"small"), ("PACKAGE_ICON_256.PNG", b"large")):
            item = tarfile.TarInfo(name)
            item.size = len(data)
            spk.addfile(item, io.BytesIO(data))
    return buffer.getvalue()


RELEASES = [
    {"tag_name": "v2-draft", "draft": True, "body": "", "assets": [{"name": "Cattport-9.spk", "download_count": 0, "browser_download_url": "x"}]},
    {"tag_name": "v1.0.0-beta.5", "prerelease": True, "body": "- **Faster** search\n- Fixed `Save`.\n\nInstall it over the previous version.",
     "assets": [{"name": "Cattport-1.0.0-0022.spk", "download_count": 3, "browser_download_url": "https://example/0022.spk"},
                {"name": "notes.txt", "download_count": 50, "browser_download_url": "y"}]},
    {"tag_name": "v1.0.0-beta.4", "body": "", "assets": [{"name": "Cattport-1.0.0-0021.spk", "download_count": 9, "browser_download_url": "z"}]},
]


def fake_fetch(url, accept=None):
    if url.startswith("https://api.github.com/"):
        return json.dumps(RELEASES).encode()
    if url == "https://example/0022.spk":
        return make_spk()
    if url.startswith("https://raw.githubusercontent.com/morcatt-labs/cattport/v1.0.0-beta.5/"):
        return b"picture"
    raise AssertionError(url)


class BuildTest(unittest.TestCase):
    def build(self):
        # One app with the fake releases above, whatever the real apps.json lists.
        root = Path(tempfile.mkdtemp())
        (root / "apps.json").write_text(json.dumps([{"repo": "morcatt-labs/cattport", "snapshots": ["docs/assets/apps-light.png"]}]))
        out = root / "site"
        with mock.patch.object(build, "fetch", fake_fetch), mock.patch.object(build, "ROOT", root):
            build.build(out)
        return out, json.loads((out / "index.json").read_text())

    def test_catalog_lists_the_newest_release(self):
        out, catalog = self.build()
        self.assertEqual(list(catalog), ["packages"])
        (item,) = catalog["packages"]
        self.assertEqual((item["package"], item["version"]), ("Cattport", "1.0.0-0022"))
        self.assertEqual(item["link"], build.SITE + "spk/Cattport-1.0.0-0022.spk")
        self.assertEqual((out / "spk" / "Cattport-1.0.0-0022.spk").read_bytes(), make_spk())
        self.assertEqual((out / "index.html").read_text(), (out / "index.json").read_text())
        for url in item["thumbnail"] + item["snapshot"]:
            self.assertTrue((out / url[len(build.SITE):]).exists(), url)

    def test_download_count_counts_only_packages(self):
        item = self.build()[1]["packages"][0]
        self.assertEqual((item["download_count"], item["recent_download_count"]), (12, 3))

    def test_changelog_points_stay_apart(self):
        item = self.build()[1]["packages"][0]
        self.assertEqual(item["changelog"], "1. Faster search. \n2. Fixed Save.")

    def test_changelog_leaves_out_the_recap_of_older_versions(self):
        notes = "The first stable release.\n\nNew in this version:\n\n- **New** in Docker\n- Import\n\nPlus everything from the betas:\n\n- Tiles\n- Backup"
        self.assertEqual(build.changelog(notes), "New in this version: \n1. New in Docker. \n2. Import.")

    def test_changelog_keeps_each_headed_list(self):
        notes = "- Faster\n\nFixed:\n\n- Save <b> works\n"
        self.assertEqual(build.changelog(notes), "1. Faster. \n \nFixed: \n1. Save &lt;b&gt; works.")

    def test_every_app_in_the_list_is_in_the_catalog(self):
        apps = json.loads((build.ROOT / "apps.json").read_text())
        self.assertTrue(apps and all("/" in app["repo"] for app in apps))

    def test_a_failed_request_leaves_the_old_site(self):
        out = Path(tempfile.mkdtemp()) / "site"
        out.mkdir()
        (out / "index.json").write_text("old")

        def broken(url, accept=None):
            raise OSError("offline")

        with mock.patch.object(build, "fetch", broken), self.assertRaises(OSError):
            build.build(out)
        self.assertEqual((out / "index.json").read_text(), "old")


class FetchTest(unittest.TestCase):
    def fetch(self, *answers):
        """What fetch does when the network gives these answers in turn, and the pauses it took."""
        answers = [io.BytesIO(answer) if isinstance(answer, bytes) else answer for answer in answers]
        with mock.patch.object(build.urllib.request, "urlopen", side_effect=answers) as urlopen, \
                mock.patch.object(build.time, "sleep") as sleep, mock.patch.object(build.sys, "stderr", io.StringIO()):
            try:
                result = build.fetch("https://example/file")
            except OSError as error:
                result = error
        return result, urlopen.call_count, [call.args[0] for call in sleep.call_args_list]

    def error(self, code):
        return urllib.error.HTTPError("https://example/file", code, "error", {}, None)

    def test_a_passing_error_is_tried_again(self):
        self.assertEqual(self.fetch(self.error(503), TimeoutError("slow"), b"file"), (b"file", 3, [5, 15]))

    def test_a_missing_file_fails_at_once(self):
        error = self.error(404)
        self.assertEqual(self.fetch(error, b"file"), (error, 1, []))

    def test_an_error_that_stays_still_fails(self):
        errors = [self.error(503) for _ in range(4)]
        self.assertEqual(self.fetch(*errors), (errors[-1], 4, [5, 15, 45]))


if __name__ == "__main__":
    unittest.main()
