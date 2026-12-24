"""Decides which images to build now. No network and no clock in here, so the rules can be tested."""
import datetime as dt
import re

from .common import URGENCY, more_urgent

HOURS = {"exploited": 6, "critical": 24, "normal": 7 * 24}
WEEKLY = dt.timedelta(days=7)
MONTHLY = dt.timedelta(days=28)
FEED_GRACE = dt.timedelta(hours=6)
RETRY_UPDATE = {"exploited": dt.timedelta(hours=24), "critical": dt.timedelta(hours=24), "normal": WEEKLY}


def parse(ts):
    return dt.datetime.strptime(ts, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc)


def stamp(t):
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def clean(text):
    return re.sub(r"[^A-Za-z0-9 .,:+_-]", "", text)[:200]


def backoff(failures):
    """Waiting time after failed builds: 1, 2, 4, 8 and then 24 hours."""
    return dt.timedelta(hours=min(2 ** (failures - 1), 24) if failures < 5 else 24)


def with_first_seen(updates, previous, now):
    """first_seen: when the update appeared. since: when it got its present urgency, which starts the clock."""
    old = {(u["package"], u["available"]): u for u in (previous or {}).get("updates", [])}
    for u in updates:
        before = old.get((u["package"], u["available"]), {})
        u["first_seen"] = before.get("first_seen", stamp(now))
        u["since"] = before["since"] if before.get("urgency") == u["urgency"] else stamp(now)
    return updates


def effective(update, built, now):
    """An update seen before the build started should be in it. If not, a mirror was late or the
    comparison is wrong, so it may ask for another build only once in a while."""
    if parse(update["first_seen"]) >= built:
        return True
    return now - built >= RETRY_UPDATE[update["urgency"]]


def summary(updates):
    top = [u for u in updates if u["urgency"] == "exploited"] or [u for u in updates if u["urgency"] == "critical"] or updates
    cves = sorted({c for u in top for c in u.get("exploited", [])})
    names = ", ".join(sorted({u["package"] for u in top})[:4])
    more = f" and {len(top) - 4} more" if len(top) > 4 else ""
    return names + more + (" (" + " ".join(cves[:3]) + ")" if cves else "")


def decide(image, now, published, updates, errors, previous, runs, inputs_digest, deprecated=False):
    """
    published: newest usable build, or None. updates: open updates with urgency, or None when unknown.
    runs: {"active": urgency or None, "failures": n, "last_failure": time} since the published build.
    """
    prev = previous or {}
    out = {"image": image, "action": "none", "urgency": "none", "reason": "up to date", "updates": updates or [],
           "errors": errors, "checked": updates is not None, "deprecated": deprecated}
    built = parse(published["build_date"]) if published else None
    failing = prev.get("feed_failing_since") or stamp(now)
    if errors:
        out["feed_failing_since"] = failing

    if published is None:
        out.update(urgency="normal", reason="no build from this pipeline yet", action="build")
    else:
        age = now - built
        live = [u for u in updates or [] if effective(u, built, now)]
        out["ignored"] = len(updates or []) - len(live)
        for u in live:
            out["urgency"] = more_urgent(out["urgency"], u["urgency"])
        blind = errors and now - parse(failing) >= FEED_GRACE
        if blind and any(u["security"] for u in live) and out["urgency"] == "normal":
            out["urgency"] = "critical"
            out["reason"] = "security updates wait and their severity is unknown: " + summary(live)
        elif live:
            out["reason"] = summary(live)
        changed = published.get("inputs_sha256") != inputs_digest
        if out["urgency"] in ("exploited", "critical"):
            out["action"] = "build"
        elif live or changed:
            out["urgency"] = "normal"
            if not live:
                out["reason"] = "our recipe or build files changed"
            out["action"] = "build" if age >= WEEKLY else "wait"
        elif age >= MONTHLY and not deprecated:
            out.update(urgency="normal", reason="monthly rebuild", action="build")

    if out["urgency"] != "none":
        if out["urgency"] == "normal":
            due = built + dt.timedelta(hours=HOURS["normal"]) if published else now
        else:
            seen = [parse(u["since"]) for u in out["updates"] if u["urgency"] == out["urgency"]]
            due = min(seen or [parse(failing)]) + dt.timedelta(hours=HOURS[out["urgency"]])
        out["due"] = stamp(due)
        out["late"] = out["urgency"] in ("exploited", "critical") and now > due

    if out["action"] == "build":
        active, failures = runs.get("active"), runs.get("failures", 0)
        if active and URGENCY.index(active) >= URGENCY.index(out["urgency"]):
            out["action"] = "running"
        elif failures and now - parse(runs["last_failure"]) < backoff(failures):
            out["action"] = "backoff"
            out["reason"] += f". {failures} failed, waiting before the next try"
    out["reason"] = clean(out["reason"])
    return out


def choose(decisions, limit, paused):
    """The builds to start in this run, most urgent first. A limit never holds back an exploited hole."""
    if paused:
        return []
    ready = sorted((d for d in decisions if d["action"] == "build"), key=lambda d: (-URGENCY.index(d["urgency"]), d["due"], d["image"]))
    urgent = [d for d in ready if d["urgency"] == "exploited"]
    rest = [d for d in ready if d["urgency"] != "exploited"]
    return urgent + rest[:max(0, limit - len(urgent))]
