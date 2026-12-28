#!/usr/bin/env python3
"""Builds the Morcatt Labs package source for Synology DSM's Package Center, from every app listed in apps.json.

For each app it takes the newest GitHub release that has a .spk, copies that file and its icons into site/,
and writes site/index.json (and the same catalog as site/index.html, which DSM reads at the site's root).
Standard library only. GITHUB_TOKEN is optional; it raises GitHub's request limit.
Usage: python3 build.py [output folder, default: site]
"""
import hashlib
import html
import http.client
import io
import json
import os
import shutil
import sys
import tarfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
# The github.io address people added redirects here; files linked through it may not load in Package Center.
SITE = "https://morcatt.com/packages/"
API = "https://api.github.com/repos/%s/releases?per_page=100"
RAW = "https://raw.githubusercontent.com/%s/%s/%s"
# Answers that usually pass by themselves, and the seconds to wait before each new try.
PASSING = {429, 500, 502, 503, 504}
PAUSES = (5, 15, 45)


def fetch(url, accept="application/vnd.github+json"):
    request = urllib.request.Request(url, headers={"Accept": accept, "User-Agent": "morcatt-labs-packages"})
    token = os.environ.get("GITHUB_TOKEN")
    if token and urllib.parse.urlsplit(url).hostname == "api.github.com":
        request.add_header("Authorization", "Bearer " + token)
    for pause in PAUSES + (None,):
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                return response.read()
        except (OSError, http.client.HTTPException) as error:
            # A missing file or a refusal stays that way, so only a passing error is worth another try.
            if pause is None or (isinstance(error, urllib.error.HTTPError) and error.code not in PASSING):
                raise
            sys.stderr.write("%s: %s; trying again in %d s\n" % (url, error, pause))
            time.sleep(pause)


def spk_parts(data):
    """The INFO fields and the two package icons inside a .spk."""
    with tarfile.open(fileobj=io.BytesIO(data)) as spk:
        info = {}
        for line in spk.extractfile("INFO").read().decode("utf-8").splitlines():
            if "=" in line:
                key, value = line.split("=", 1)
                info[key.strip()] = value.strip().strip('"')
        icons = {name: spk.extractfile(name).read() for name in ("PACKAGE_ICON.PNG", "PACKAGE_ICON_256.PNG") if name in spk.getnames()}
    return info, icons


def _plain(text):
    return html.escape(text.replace("**", "").replace("`", "").strip(), quote=False)


def changelog(notes):
    """The release notes' lists for "What's new": "Heading:\n1. Point.\n2. Point.", lists apart by an empty line.

    Package Center drops every tag from a third-party source, <br/> too, and runs the text together. Each line ends in
    " \n" instead: where the line break is lost, the space still keeps "Heading: 1. Point. 2. Point." apart.
    A line ending in ":" just before a list is its heading. A heading that starts with "Plus" recaps older versions
    and is left out, so "What's new" stays about this one.
    """
    sections = []
    heading = None
    points = None
    for line in (notes or "").splitlines():
        line = line.strip()
        if line.startswith(("- ", "* ")):
            if points is None:
                points = []
                sections.append((heading, points))
            text = _plain(line[2:])
            points.append(text if text.endswith((".", "!", "?", ":")) else text + ".")
        elif line:
            # Any other text ends the list; it is the next list's heading only if it ends in ":".
            heading = line[:-1].strip() if line.endswith(":") else None
            points = None
    parts = []
    for title, points in sections:
        if title and title.lower().startswith("plus"):
            continue
        lines = ["%d. %s" % (number, point) for number, point in enumerate(points, 1)]
        parts.append(" \n".join(([_plain(title) + ":"] if title else []) + lines))
    return " \n \n".join(parts)


def newest(releases):
    """The newest published release with a .spk, prereleases included (they are the betas), and that file."""
    for release in releases:
        if release.get("draft"):
            continue
        for asset in release.get("assets", []):
            if asset["name"].endswith(".spk"):
                return release, asset
    return None, None


def downloads(releases):
    """Every .spk of the app ever downloaded from GitHub Releases."""
    return sum(int(asset.get("download_count", 0)) for release in releases for asset in release.get("assets", [])
               if asset["name"].endswith(".spk"))


def app_entry(app, releases, data, out):
    release, asset = newest(releases)
    info, icons = spk_parts(data)
    package = info["package"]
    (out / "spk").mkdir(parents=True, exist_ok=True)
    (out / "spk" / asset["name"]).write_bytes(data)
    thumbnails = []
    for name, size in (("PACKAGE_ICON.PNG", 72), ("PACKAGE_ICON_256.PNG", 256)):
        if name in icons:
            path = "images/%s_%d.png" % (package, size)
            (out / "images").mkdir(parents=True, exist_ok=True)
            (out / path).write_bytes(icons[name])
            thumbnails.append(SITE + path)
    snapshots = []
    for index, source in enumerate(app.get("snapshots", []), 1):
        path = "images/%s_snapshot_%d%s" % (package, index, Path(source).suffix or ".png")
        (out / path).write_bytes(fetch(RAW % (app["repo"], release["tag_name"], source), accept="*/*"))
        snapshots.append(SITE + path)
    return {
        "package": package,
        "version": info["version"],
        "dname": info.get("displayname", package),
        "desc": info.get("description", ""),
        "price": 0,
        "download_count": downloads(releases),
        "recent_download_count": int(asset.get("download_count", 0)),
        # Served from this site, so DSM never has to follow a redirect to download it.
        "link": SITE + "spk/" + asset["name"],
        "size": len(data),
        "md5": hashlib.md5(data).hexdigest(),
        "thumbnail": thumbnails,
        "thumbnail_retina": thumbnails[-1:],
        "snapshot": snapshots,
        "qinst": True,
        "qstart": True,
        "qupgrade": True,
        "depsers": None,
        "deppkgs": None,
        "conflictpkgs": None,
        "start": True,
        "maintainer": info.get("maintainer", "Morcatt Labs"),
        "maintainer_url": info.get("maintainer_url", ""),
        "distributor": info.get("maintainer", "Morcatt Labs"),
        "distributor_url": info.get("maintainer_url", ""),
        "support_url": info.get("support_url", ""),
        "changelog": changelog(release.get("body")),
        "thirdparty": True,
        "category": 0,
        "subcategory": 0,
        "type": 0,
        "silent_install": False,
        "silent_uninstall": False,
        "silent_upgrade": False,
        "auto_upgrade_from": None,
        "os_min_ver": info.get("os_min_ver", ""),
        "firmware": info.get("os_min_ver", ""),
        "beta": False,
    }


def build(out):
    """Everything is asked for first, so a failed request never publishes a half-empty catalog."""
    apps = json.loads((ROOT / "apps.json").read_text(encoding="utf-8"))
    gathered = []
    for app in apps:
        releases = json.loads(fetch(API % app["repo"]))
        release, asset = newest(releases)
        if asset is None:
            sys.stderr.write("%s has no release with a .spk yet; skipped\n" % app["repo"])
            continue
        gathered.append((app, releases, fetch(asset["browser_download_url"], accept="application/octet-stream")))
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    packages = [app_entry(app, releases, data, out) for app, releases, data in gathered]
    # DSM 7 reads only "packages"; keyrings and signatures were removed in DSM 7.0.
    body = json.dumps({"packages": packages}, ensure_ascii=False, indent=2) + "\n"
    for name in ("index.html", "index.json"):
        (out / name).write_text(body, encoding="utf-8")
    (out / ".nojekyll").write_text("", encoding="utf-8")
    return out


if __name__ == "__main__":
    sys.stdout.write("%s\n" % build(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "site"))
