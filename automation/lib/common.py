import hashlib
import json
import os
import re
import urllib.request

import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
AUTO = os.path.join(ROOT, "automation")
UA = {"User-Agent": "cloud-images-automation/1.0"}
URGENCY = ("none", "normal", "critical", "exploited")
IMAGE_ID = re.compile(r"[a-z][a-z-]*-[0-9a-z.]{1,12}")
TAG = re.compile(r"(?P<id>[a-z][a-z-]*-[0-9a-z.]{1,12}?)-(?P<build>\d{8}\.\d{1,9})")


def get(url, timeout=120, headers=None):
    if not url.startswith("https://"):
        raise ValueError(f"not an https address: {url}")
    last = None
    for _ in range(3):
        try:
            req = urllib.request.Request(url, headers={**UA, **(headers or {})})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code in (401, 403, 404):
                raise
            last = e
        except OSError as e:
            last = e
    raise last


def get_json(url, **kw):
    return json.loads(get(url, **kw))


def load_json(path, default=None):
    try:
        with open(path) as f:
            return json.load(f)
    except FileNotFoundError:
        return default


def write_json(path, data):
    tmp = path + ".part"
    with open(tmp, "w") as f:
        json.dump(data, f, indent=2, sort_keys=True)
        f.write("\n")
    os.replace(tmp, path)


def recipes():
    """Every Linux and FreeBSD recipe by image id, for example debian-13."""
    out = {}
    base = os.path.join(ROOT, "os")
    for d in sorted(os.listdir(base)):
        for fn in sorted(os.listdir(os.path.join(base, d))):
            if not fn.endswith(".yaml"):
                continue
            path = os.path.join(base, d, fn)
            with open(path) as f:
                spec = yaml.safe_load(f)
            spec["version"] = str(spec["version"])
            spec["id"] = f"{spec['name']}-{spec['version']}"
            spec["recipe"] = os.path.relpath(path, ROOT)
            out[spec["id"]] = spec
    return out


def public_names():
    with open(os.path.join(ROOT, "publish", "allowed-os.txt")) as f:
        return {l.strip() for l in f if l.strip() and not l.startswith("#")}


def accepted(image):
    """Packages of this image that may vanish, with the reason."""
    with open(os.path.join(AUTO, "accepted.yaml")) as f:
        return (yaml.safe_load(f) or {}).get(image, {})


def inputs_digest(spec):
    """Fingerprint of everything of ours that goes into an image."""
    files = ["build", spec["recipe"]]
    if spec["package_manager"] == "pkg":
        files.append("build-bsd")
    files += sorted("files/" + f for f in os.listdir(os.path.join(ROOT, "files")))
    h = hashlib.sha256()
    for f in files:
        with open(os.path.join(ROOT, f), "rb") as fh:
            h.update(f.encode() + b"\0" + hashlib.sha256(fh.read()).digest())
    return h.hexdigest()


def eol_date(spec):
    """Support end from the copy in this repository, so an outside outage changes nothing."""
    e = spec.get("eol")
    if not e:
        return None
    return (load_json(os.path.join(AUTO, "eol.json"), {}).get(e["product"]) or {}).get(str(e["cycle"]))


def more_urgent(a, b):
    return a if URGENCY.index(a) >= URGENCY.index(b) else b
