"""Published builds, read from GitHub releases or from the folder of a private builder."""
import json
import os
import re
import urllib.parse

from .common import TAG, ROOT, get, get_json, load_json

REPO = os.environ.get("GH_REPO", "VMArea/cloud-images")
WITHDRAWN = re.compile(r"\AWithdrawn: (.{1,300})")


def _headers():
    token = os.environ.get("GH_TOKEN")
    h = {"Accept": "application/vnd.github+json"}
    if token:
        h["Authorization"] = f"Bearer {token}"
    return h


def releases():
    out, page = [], 1
    while True:
        got = get_json(f"https://api.github.com/repos/{REPO}/releases?per_page=100&page={page}", headers=_headers())
        out += got
        if len(got) < 100:
            return out
        page += 1


def from_release(r):
    m = TAG.fullmatch(r["tag_name"])
    if not m or r["draft"]:
        return None
    w = WITHDRAWN.match(r.get("body") or "")
    return {"image": m["id"], "build": m["build"], "tag": r["tag_name"], "published_at": r["published_at"],
            "withdrawn": w.group(1).strip() if w else None, "assets": {a["name"]: a["browser_download_url"] for a in r["assets"]}}


def order(build):
    day, _, n = build.partition(".")
    return int(day), int(n or 0)


def by_image(items):
    out = {}
    for b in items:
        if b:
            out.setdefault(b["image"], []).append(b)
    for l in out.values():
        l.sort(key=lambda b: order(b["build"]), reverse=True)
    return out


def github():
    """Builds per image, newest first, and the images of the older combined release that nothing replaced yet."""
    raw = releases()
    builds = by_image(from_release(r) for r in raw)
    legacy = load_json(os.path.join(ROOT, "publish", "legacy.json"), {"images": []})
    live = {r["tag_name"]: r for r in raw if not r["draft"]}
    for row in legacy["images"]:
        image, rel = f"{row['os']}-{row['version']}", live.get(legacy["release"])
        if not rel:
            continue
        w = WITHDRAWN.match(rel.get("body") or "")
        stem = row["file"][: -len(".qcow2")]
        builds.setdefault(image, []).append({
            "image": image, "build": row["date"], "tag": legacy["release"], "published_at": rel["published_at"], "legacy": row,
            "withdrawn": w.group(1).strip() if w else None,
            "assets": {a["name"]: a["browser_download_url"] for a in rel["assets"] if a["name"].startswith(stem + ".")}})
    return builds


def local(folder):
    items = []
    for tag in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        m = TAG.fullmatch(tag)
        d = os.path.join(folder, tag)
        if m and os.path.exists(os.path.join(d, "SHA256SUMS")):
            w = os.path.join(d, "WITHDRAWN")
            reason = open(w).read().strip() if os.path.exists(w) else None
            items.append({"image": m["id"], "build": m["build"], "tag": tag, "published_at": None, "withdrawn": reason,
                          "assets": {f: "file:" + os.path.join(d, f) for f in os.listdir(d)}})
    return by_image(items)


def current(builds):
    return next((b for b in builds if not b["withdrawn"]), None)


def asset(build, suffix):
    """A JSON file of a build, or None."""
    if build.get("legacy"):
        name = build["legacy"]["file"][: -len(".qcow2")] + suffix
    else:
        name = build["tag"] + suffix
    url = build["assets"].get(name)
    if not url:
        return None
    if url.startswith("file:"):
        return load_json(url[5:])
    if urllib.parse.urlparse(url).hostname != "github.com":
        raise ValueError(f"unexpected address {url}")
    return json.loads(get(url))
