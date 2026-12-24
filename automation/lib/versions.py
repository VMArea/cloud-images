"""Version comparison for rpm, deb, pacman and FreeBSD pkg."""
import re


def _cmp(a, b):
    return (a > b) - (a < b)


def rpmvercmp(a, b):
    if a == b:
        return 0
    i = j = 0
    while i < len(a) or j < len(b):
        while i < len(a) and not (a[i].isalnum() or a[i] in "~^"):
            i += 1
        while j < len(b) and not (b[j].isalnum() or b[j] in "~^"):
            j += 1
        ca, cb = a[i:i + 1], b[j:j + 1]
        if ca == "~" or cb == "~":
            if ca != "~":
                return 1
            if cb != "~":
                return -1
            i, j = i + 1, j + 1
            continue
        if ca == "^" or cb == "^":
            if not ca:
                return -1
            if not cb:
                return 1
            if ca != "^":
                return 1
            if cb != "^":
                return -1
            i, j = i + 1, j + 1
            continue
        if not ca or not cb:
            break
        kind = r"\d+" if ca.isdigit() else r"[A-Za-z]+"
        ma, mb = re.match(kind, a[i:]), re.match(kind, b[j:])
        if not mb:
            return 1 if ca.isdigit() else -1
        sa, sb = ma.group(), mb.group()
        i, j = i + len(sa), j + len(sb)
        r = _cmp(int(sa), int(sb)) if ca.isdigit() else _cmp(sa, sb)
        if r:
            return r
    return _cmp(len(a) - i > 0, len(b) - j > 0)


def _evr(v):
    epoch, sep, rest = v.partition(":")
    if not sep:
        epoch, rest = None, v
    ver, sep, rel = rest.rpartition("-")
    if not sep:
        ver, rel = rest, ""
    return epoch, ver, rel


def rpm(a, b):
    """The epoch only counts when both sides state one: our manifests do not record it."""
    ea, va, ra = _evr(a)
    eb, vb, rb = _evr(b)
    if ea is not None and eb is not None and int(ea) != int(eb):
        return _cmp(int(ea), int(eb))
    return rpmvercmp(va, vb) or (rpmvercmp(ra, rb) if ra and rb else 0)


def pacman(a, b):
    ea, va, ra = _evr(a)
    eb, vb, rb = _evr(b)
    return _cmp(int(ea or 0), int(eb or 0)) or rpmvercmp(va, vb) or (rpmvercmp(ra, rb) if ra and rb else 0)


def _deb_order(c):
    if c == "~":
        return -1
    if not c or c.isdigit():
        return 0
    return ord(c) if c.isalpha() else ord(c) + 256


def _deb_part(a, b):
    while a or b:
        while (a and not a[0].isdigit()) or (b and not b[0].isdigit()):
            r = _cmp(_deb_order(a[:1]), _deb_order(b[:1]))
            if r:
                return r
            a = a[1:] if a and not a[0].isdigit() else a
            b = b[1:] if b and not b[0].isdigit() else b
        na, nb = re.match(r"\d*", a).group(), re.match(r"\d*", b).group()
        r = _cmp(int(na or 0), int(nb or 0))
        if r:
            return r
        a, b = a[len(na):], b[len(nb):]
    return 0


def deb(a, b):
    ea, va, ra = _evr(a)
    eb, vb, rb = _evr(b)
    return _cmp(int(ea or 0), int(eb or 0)) or _deb_part(va, vb) or _deb_part(ra or "0", rb or "0")


def pkg(a, b):
    def split(v):
        v, _, epoch = v.partition(",")
        v, _, rev = v.partition("_")
        return int(epoch or 0), v, int(rev or 0)
    ea, va, ra = split(a)
    eb, vb, rb = split(b)
    return _cmp(ea, eb) or rpmvercmp(va, vb) or _cmp(ra, rb)


COMPARE = {"apt": deb, "dnf": rpm, "zypper": rpm, "pacman": pacman, "pkg": pkg}
