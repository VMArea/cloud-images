"""Finds updates that exist for a published image but are not in it, and the holes they close."""
import gzip
import io
import json
import lzma
import os
import re
import subprocess
import tarfile
import xml.etree.ElementTree as ET

import yaml

from . import versions
from .common import AUTO, get, get_json

CVE = re.compile(r"CVE-\d{4}-\d{4,}")


def config():
    with open(os.path.join(AUTO, "repos.yaml")) as f:
        return yaml.safe_load(f)


def unpack(data):
    if data[:2] == b"\x1f\x8b":
        return gzip.decompress(data)
    if data[:6] == b"\xfd7zXZ\x00":
        return lzma.decompress(data)
    if data[:4] == b"\x28\xb5\x2f\xfd":
        return subprocess.run(["zstd", "-dc"], input=data, capture_output=True, check=True).stdout
    return data


class Fetcher:
    """One download per address and run, so that three systems do not fetch the same feed three times."""

    def __init__(self):
        self.memo = {}

    def __call__(self, key, make):
        if key not in self.memo:
            try:
                self.memo[key] = (make(), None)
            except Exception as e:
                self.memo[key] = (None, f"{type(e).__name__}: {e}"[:300])
        value, error = self.memo[key]
        if error:
            raise RuntimeError(f"{key}: {error}")
        return value


def _tag(el):
    return el.tag.rsplit("}", 1)[-1]


def parse_repomd(data):
    out = {}
    for d in ET.fromstring(data):
        if _tag(d) == "data":
            loc = next((c.get("href") for c in d if _tag(c) == "location"), None)
            out[d.get("type")] = loc
    return out


PRIMARY = re.compile(rb'<name>([^<&]+)</name>\s*<arch>([^<]+)</arch>\s*<version epoch="(\d+)" ver="([^"&]+)" rel="([^"&]+)"/>')


def parse_primary(data):
    """name -> list of epoch:version-release. The pattern is many times faster than a full parse,
    and the count in the file tells whether it found every package."""
    out = {}
    found = PRIMARY.findall(data)
    count = re.search(rb'<metadata[^>]* packages="(\d+)"', data)
    if count and int(count.group(1)) == len(found):
        for name, arch, epoch, ver, rel in found:
            if arch in (b"x86_64", b"noarch"):
                out.setdefault(name.decode(), []).append(f"{epoch.decode()}:{ver.decode()}-{rel.decode()}")
        return out
    for _, el in ET.iterparse(io.BytesIO(data)):
        if _tag(el) != "package":
            continue
        got = {_tag(c): c for c in el}
        if got["arch"].text in ("x86_64", "noarch"):
            v = got["version"]
            out.setdefault(got["name"].text, []).append(f"{v.get('epoch') or 0}:{v.get('ver')}-{v.get('rel')}")
        el.clear()
    return out


def parse_updateinfo(data):
    """Security advisories: id, severity, issued, cves, packages as (name, evr)."""
    out = []
    for block in re.findall(rb"<update [^>]*type=\"security\".*?</update>", data, re.S):
        el = ET.fromstring(block)
        adv = {"id": el.findtext("id"), "severity": (el.findtext("severity") or "").strip().lower(), "cves": set(), "packages": []}
        issued = el.find("issued")
        adv["issued"] = (issued.get("date") if issued is not None else "") or ""
        for r in el.iter("reference"):
            adv["cves"].update(CVE.findall(f"{r.get('id') or ''} {r.get('title') or ''} {r.get('href') or ''}"))
        adv["cves"].update(CVE.findall(f"{el.findtext('title') or ''} {el.findtext('description') or ''}"))
        for p in el.iter("package"):
            if p.get("arch") in ("x86_64", "noarch"):
                adv["packages"].append((p.get("name"), f"{p.get('epoch') or 0}:{p.get('version')}-{p.get('release')}"))
        out.append(adv)
    return out


def parse_deb_packages(data):
    """name -> (version, source name, source version)"""
    out = {}
    for block in data.decode("utf-8", "replace").split("\n\n"):
        f = dict(l.split(": ", 1) for l in block.splitlines() if ": " in l and not l.startswith(" "))
        if "Package" not in f or "Version" not in f:
            continue
        src, sver = f["Package"], f["Version"]
        if f.get("Source"):
            m = re.match(r"(\S+)(?: \((.+)\))?$", f["Source"])
            src, sver = m.group(1), m.group(2) or sver
        old = out.get(f["Package"])
        if not old or versions.deb(old[0], f["Version"]) < 0:
            out[f["Package"]] = (f["Version"], src, sver)
    return out


def parse_pacman_db(data):
    out = {}
    with tarfile.open(fileobj=io.BytesIO(unpack(data))) as t:
        for m in t:
            if m.name.endswith("/desc"):
                fields = t.extractfile(m).read().decode("utf-8", "replace").split("\n\n")
                d = {b.split("\n")[0].strip("%"): b.split("\n")[1] for b in fields if "\n" in b}
                out[d["NAME"]] = d["VERSION"]
    return out


def parse_packagesite(data):
    out = {}
    with tarfile.open(fileobj=io.BytesIO(unpack(data))) as t:
        for line in t.extractfile("packagesite.yaml"):
            p = json.loads(line)
            old = out.get(p["name"])
            if not old or versions.pkg(old, p["version"]) < 0:
                out[p["name"]] = p["version"]
    return out


def parse_vuxml(data):
    """List of (names, ranges, cves); a range is a list of (operator, version)."""
    out = []
    for _, el in ET.iterparse(io.BytesIO(data)):
        if _tag(el) != "vuln":
            continue
        cves = {c.text for c in el.iter() if _tag(c) == "cvename" and c.text}
        for p in el.iter():
            if _tag(p) == "package":
                names = [c.text for c in p if _tag(c) == "name"]
                ranges = [[(_tag(o), o.text) for o in r] for r in p if _tag(r) == "range"]
                out.append((names, ranges, cves))
        el.clear()
    return out


def in_range(version, rng):
    ok = {"lt": lambda c: c < 0, "le": lambda c: c <= 0, "eq": lambda c: c == 0, "ge": lambda c: c >= 0, "gt": lambda c: c > 0}
    return all(ok[op](versions.pkg(version, v)) for op, v in rng)


def is_module(evr):
    return ".module" in evr


def newest_rpm(installed, candidates):
    if is_module(installed):
        stream = installed.split("-")[0].split(".")[:2]
        candidates = [c for c in candidates if is_module(c) and c.split(":", 1)[1].split("-")[0].split(".")[:2] == stream]
    else:
        candidates = [c for c in candidates if not is_module(c)]
    best = None
    for c in candidates:
        if best is None or versions.rpm(best, c) < 0:
            best = c
    return best


def rpm_updates(installed, primaries):
    out = []
    for name, have in installed.items():
        best = newest_rpm(have, [c for p in primaries for c in p.get(name, [])])
        if best and versions.rpm(have, best) < 0:
            out.append({"package": name, "installed": have, "available": best.split(":", 1)[1], "_evr": best, "security": False, "severity": "", "cves": set()})
    return out


def apply_advisories(updates, advisories, by_name_since=None):
    """With by_name_since, match on the package name alone, for repositories without advisories."""
    pending = {u["package"]: u for u in updates}
    for adv in advisories:
        if by_name_since and adv["issued"][:10] < by_name_since:
            continue
        for name, evr in adv["packages"]:
            u = pending.get(name)
            if not u:
                continue
            if not by_name_since and (is_module(evr) != is_module(u["installed"]) or versions.rpm(u["installed"], evr) >= 0 or versions.rpm(evr, u["_evr"]) > 0):
                continue
            u["security"] = True
            u["cves"] |= adv["cves"]
            if adv["severity"] == "critical":
                u["severity"] = "critical"


def rpm_repo(fetch, url, kind):
    md = fetch(url + "/repodata/repomd.xml", lambda: parse_repomd(get(url + "/repodata/repomd.xml")))
    if kind not in md:
        return None
    parse = parse_primary if kind == "primary" else parse_updateinfo
    return fetch(f"{url} {kind}", lambda: parse(unpack(get(f"{url}/{md[kind]}"))))


def find_rpm(cfg, spec, installed, since, fetch):
    v = spec["version"]
    urls = [u.format(v=v) for u in cfg["repos"]]
    updates = rpm_updates(installed, [rpm_repo(fetch, u, "primary") for u in urls])
    error = None
    if updates:
        try:
            for u in urls:
                apply_advisories(updates, rpm_repo(fetch, u, "updateinfo") or [])
            for u in cfg.get("advisories_by_name", []):
                apply_advisories(updates, rpm_repo(fetch, u.format(v=v), "updateinfo") or [], by_name_since=since)
        except RuntimeError as e:
            error = str(e)
    return updates, error


def deb_updates(installed, regular, security):
    out = []
    for name, have in installed.items():
        best, sec = None, False
        for table, is_sec in [(t, False) for t in regular] + [(t, True) for t in security]:
            c = table.get(name)
            if c and versions.deb(have, c[0]) < 0:
                sec = sec or is_sec
                if best is None or versions.deb(best[0], c[0]) < 0:
                    best = c
        if best:
            out.append({"package": name, "installed": have, "available": best[0], "source": best[1], "source_version": best[2], "security": sec, "severity": "", "cves": set()})
    return out


def debian_source(update):
    """Signed kernels are built from their own source package, but the tracker files them under linux
    with the version that the binary package has."""
    if update["source"].startswith("linux-signed-"):
        return "linux", update["available"]
    return update["source"], update["source_version"]


def apply_debian_tracker(updates, tracker, codename):
    for u in updates:
        source, available = debian_source(u)
        for cve, info in tracker.get(source, {}).items():
            fixed = (info.get("releases", {}).get(codename) or {}).get("fixed_version")
            if not cve.startswith("CVE-") or not fixed or fixed == "0":
                continue
            if versions.deb(re.sub(r"\+b\d+$", "", u["installed"]), fixed) < 0 and versions.deb(fixed, available) <= 0:
                u["cves"].add(cve)
                u["security"] = True


def apply_ubuntu_notices(updates, notices, codename):
    pending = {u["package"]: u for u in updates}
    for n in notices:
        for p in (n.get("release_packages") or {}).get(codename, []):
            u = pending.get(p.get("name"))
            if u and versions.deb(u["installed"], p["version"]) < 0 and versions.deb(p["version"], u["available"]) <= 0:
                u["security"] = True
                u["cves"].update(CVE.findall(" ".join(n.get("cves_ids") or [])))


def ubuntu_notices(url, codename, since):
    out, offset = [], 0
    while offset < 400:
        page = get_json(f"{url}?release={codename}&order=newest&limit=20&offset={offset}")["notices"]
        out += page
        if not page or page[-1]["published"][:10] < since:
            break
        offset += 20
    return out


def find_deb(cfg, spec, installed, since, fetch):
    code = cfg["codenames"][spec["version"]]

    def table(base, suite):
        out = []
        for comp in cfg["components"]:
            url = f"{base}/dists/{suite.format(code=code)}/{comp}/binary-amd64/Packages.xz"
            out.append(fetch(url, lambda: parse_deb_packages(unpack(get(url)))))
        return out

    regular = [t for s in cfg["suites"] for t in table(cfg["base"], s)]
    updates = deb_updates(installed, regular, table(cfg["security"]["base"], cfg["security"]["suite"]))
    if not updates:
        return updates, None
    try:
        if cfg.get("tracker"):
            apply_debian_tracker(updates, fetch(cfg["tracker"], lambda: get_json(cfg["tracker"], timeout=300)), code)
        if cfg.get("notices"):
            key = f"{cfg['notices']} {code} {since}"
            apply_ubuntu_notices(updates, fetch(key, lambda: ubuntu_notices(cfg["notices"], code, since)), code)
    except RuntimeError as e:
        return updates, str(e)
    return updates, None


def simple_updates(installed, table, compare):
    return [{"package": n, "installed": have, "available": table[n], "security": False, "severity": "", "cves": set()}
            for n, have in installed.items() if n in table and compare(have, table[n]) < 0]


def apply_arch_tracker(updates, issues):
    pending = {u["package"]: u for u in updates}
    for i in issues:
        for name in i["packages"]:
            u = pending.get(name)
            if u and i.get("fixed") and versions.pacman(u["installed"], i["fixed"]) < 0 and versions.pacman(i["fixed"], u["available"]) <= 0:
                u["security"] = True
                u["cves"].update(c for c in i["issues"] if c.startswith("CVE-"))
                if i["severity"] == "Critical":
                    u["severity"] = "critical"


def find_pacman(cfg, spec, installed, since, fetch):
    table = {}
    for url in cfg["repos"]:
        for n, v in fetch(url, lambda: parse_pacman_db(get(url))).items():
            table.setdefault(n, v)
    updates = simple_updates(installed, table, versions.pacman)
    try:
        apply_arch_tracker(updates, fetch(cfg["tracker"], lambda: get_json(cfg["tracker"])))
    except RuntimeError as e:
        return updates, str(e)
    return updates, None


def bsd_base(version):
    """14.5-RELEASE-p3 -> 14.5_3"""
    m = re.match(r"(\d+\.\d+)-RELEASE(?:-p(\d+))?$", version)
    return f"{m.group(1)}_{m.group(2) or 0}" if m else version


def apply_vuxml(updates, installed, vulns):
    pending = {u["package"]: u for u in updates}
    base = bsd_base(installed.get("freebsd-base", ""))
    for names, ranges, cves in vulns:
        if "FreeBSD" in names or "FreeBSD-kernel" in names:
            for r in ranges:
                if base and in_range(base, r) and any(op == "ge" and v == base.split("_")[0] for op, v in r):
                    fix = next((v for op, v in r if op == "lt"), None)
                    if not fix:
                        continue
                    u = pending.get("freebsd-base")
                    if not u:
                        u = {"package": "freebsd-base", "installed": installed["freebsd-base"], "available": fix, "security": True, "severity": "", "cves": set()}
                        updates.append(u)
                        pending["freebsd-base"] = u
                    if versions.pkg(u["available"], fix) < 0:
                        u["available"] = fix
                    u["cves"] |= cves
        for n in names:
            u = pending.get(n)
            if u and n != "freebsd-base" and any(in_range(u["installed"], r) and not in_range(u["available"], r) for r in ranges):
                u["security"] = True
                u["cves"] |= cves


def find_pkg(cfg, spec, installed, since, fetch):
    major, _, minor = spec["version"].partition(".")
    url = cfg["ports"].format(major=major)
    table = dict(fetch(url, lambda: parse_packagesite(get(url))))
    if any(n.startswith("FreeBSD-") for n in installed):
        base = cfg["base"].format(major=major, minor=minor)
        try:
            table.update({n: v for n, v in fetch(base, lambda: parse_packagesite(get(base))).items() if n.startswith("FreeBSD-")})
        except RuntimeError as e:
            # A new release can lack this folder. The hole list below still covers the base system.
            if "404" not in str(e):
                raise
    updates = simple_updates(installed, table, versions.pkg)
    try:
        apply_vuxml(updates, installed, fetch(cfg["tracker"], lambda: parse_vuxml(unpack(get(cfg["tracker"], timeout=300)))))
    except RuntimeError as e:
        return updates, str(e)
    return updates, None


FIND = {"deb": find_deb, "rpm": find_rpm, "pacman": find_pacman, "pkg": find_pkg}


def exploited(cfg, fetch):
    """CVE id -> date it was listed as exploited."""
    def load():
        d = get_json(cfg["exploited"])["vulnerabilities"]
        if len(d) < 500:
            raise ValueError("list is implausibly short")
        return {v["cveID"]: v for v in d}
    return fetch(cfg["exploited"], load)


def rated_critical(cfg, fetch):
    out = set()
    for url in cfg["ratings"]:
        for adv in rpm_repo(fetch, url, "updateinfo") or []:
            if adv["severity"] == "critical":
                out |= adv["cves"]
    return out


KERNEL = re.compile(r"^(linux|kernel(-core|-default(-base)?)?|linux-image-.*|FreeBSD-kernel-generic)$")


def rate(updates, listed, critical, since, has_cves=True):
    """Adds the urgency of each update: exploited, critical or normal."""
    for u in updates:
        u["exploited"] = sorted(u["cves"] & set(listed))
        if not has_cves and not u["cves"]:
            # No hole list for this system: fall back to the product name of newly listed holes.
            for cve, v in listed.items():
                product = v["product"].lower()
                same = product == u["package"].lower() or (v["vendorProject"] == "Linux" and "kernel" in product and KERNEL.match(u["package"]))
                if same and v["dateAdded"] >= since:
                    u["exploited"].append(cve)
        if u["exploited"]:
            u["urgency"] = "exploited"
        elif u["severity"] == "critical" or u["cves"] & critical:
            u["urgency"] = "critical"
        else:
            u["urgency"] = "normal"
    return updates


def inspect(spec, packages, since, cfg, fetch):
    """Everything known about one image. Raises RuntimeError when the package lists cannot be read."""
    c = cfg[spec["name"]]
    installed = {p["name"]: p["version"] for p in packages}
    updates, error = FIND[c["kind"]](c, spec, installed, since, fetch)
    errors = [error] if error else []
    listed, critical = {}, set()
    try:
        listed = exploited(cfg, fetch)
    except RuntimeError as e:
        errors.append(str(e))
    try:
        critical = rated_critical(cfg, fetch)
    except RuntimeError as e:
        errors.append(str(e))
    rate(updates, listed, critical, since, has_cves=c["kind"] != "pacman" and "advisories_by_name" not in c)
    for u in updates:
        u.pop("_evr", None)
        u["cves"] = sorted(u["cves"])
    return updates, errors
