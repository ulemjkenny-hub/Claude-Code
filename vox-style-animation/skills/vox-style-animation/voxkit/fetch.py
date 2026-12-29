"""Find and download pictures you may use, and keep the credit with the file.

  python -m voxkit.fetch search "New York Stock Exchange 1929" [--from loc|commons] [-n 8]
  python -m voxkit.fetch get <commons File:... | loc item url> out.jpg [--width 3000]

Search prints title, date, licence, size and a page link. Look at the page before using a picture: a search hit is not
proof that it shows what the script says."""
import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

UA = {"User-Agent": "Mozilla/5.0 (compatible; VoxAnimationKit/1.0; documentary graphics)"}


def http(url, tries=5):
    url = re.sub(r'^http:', 'https:', url)
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=90) as r:
                b = r.read()
            if b[:1] == b"{" and b'"cirrussearch-too-busy-error"' in b[:200]:
                raise OSError("search is busy")
            return b
        except (urllib.error.HTTPError, OSError) as e:
            if isinstance(e, urllib.error.HTTPError) and e.code not in (429, 500, 502, 503, 504):
                raise
            if i == tries - 1:
                raise
            ra = getattr(e, 'headers', None) and e.headers.get('Retry-After')
            wait = min(180, max(3 * (i + 1), int(ra) + 2 if ra and ra.isdigit() else 0))  # the archives throttle: wait as told, never hammer
            print(f"  the archive asks to wait {wait}s", file=sys.stderr, flush=True)
            time.sleep(wait)


def strip(s):
    s = re.sub(r"\s+", " ", re.sub("<[^>]+>", " ", s or "")).strip()
    s = re.sub(r"\s*date QS:\S+", "", s)  # Commons leaves machine data in its date and author fields
    return "unknown" if s.lower().startswith("unknown author") else s


def standard(url, size, width):
    """Wikimedia asks tools to take its standard sizes and refuses most requests for originals."""
    url = url.split("?")[0]
    w = next((w for w in (3840, 1920, 1280, 960) if w < size[0] and w <= max(width, 960) * 1.3), None)
    if not w or "/commons/" not in url or "/thumb/" in url:
        return url
    head, name = url.rsplit("/", 1)
    ext = ".jpg" if name.lower().endswith((".tif", ".tiff")) else ""
    return head.replace("/commons/", "/commons/thumb/") + f"/{name}/{'lossy-page1-' if ext else ''}{w}px-{name}{ext}"


def commons(q=None, title=None, n=8, width=3000):
    p = {"action": "query", "format": "json", "prop": "imageinfo", "iiprop": "url|size|extmetadata|mime"}
    p |= {"titles": title} if title else {"generator": "search", "gsrnamespace": 6, "gsrlimit": n, "gsrsearch": q + " filetype:bitmap"}
    d = json.loads(http("https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode(p)))
    out = []
    for v in sorted(d.get("query", {}).get("pages", {}).values(), key=lambda v: v.get("index", 0)):
        if "imageinfo" not in v:
            continue
        i = v["imageinfo"][0]
        m = {k: strip(x.get("value", "")) for k, x in i.get("extmetadata", {}).items() if isinstance(x.get("value"), str)}
        out.append(dict(id=v["title"], title=m.get("ObjectName") or v["title"], date=m.get("DateTimeOriginal", ""), licence=m.get("LicenseShortName", "?"), author=m.get("Artist", ""),
                        size=(i["width"], i["height"]), page=i["descriptionurl"], url=i["url"], about=m.get("ImageDescription", "")[:220]))
    return out


def loc(q, n=8):
    d = json.loads(http("https://www.loc.gov/photos/?" + urllib.parse.urlencode({"q": q, "fo": "json", "c": n})))
    out = []
    for r in d.get("results", [])[:n]:
        im = r.get("image_url") or []
        it = r.get("item", {})
        out.append(dict(id=r.get("id") or r.get("url"), title=strip(r.get("title")), date=str(r.get("date", "")), licence=strip(str(it.get("rights_advisory") or it.get("rights") or "see page")),
                        author=", ".join(r.get("contributor", [])[:2]), size=None, page=r.get("url"), url=(im[-1].split("#")[0] if im else None), about=strip(" ".join(r.get("description", [])))[:220]))
    return out


def loc_best(item):
    """Largest JPEG or TIFF of a Library of Congress item."""
    d = json.loads(http(item.rstrip("/") + "/?fo=json"))
    fs = [f for r in d.get("resources", []) for g in r.get("files", []) for f in g if f.get("url") and f.get("mimetype") in ("image/jpeg", "image/tiff")]
    fs.sort(key=lambda f: ((f.get("size") or 0) < 60e6, f.get("width") or 0))
    it = d.get("item", {})
    return fs[-1]["url"], dict(title=strip(it.get("title")), date=str(it.get("date", "")), licence=strip(str(it.get("rights_advisory") or it.get("rights_information") or "see page")), author=", ".join(map(str, it.get("contributor_names", [])[:2])), page=item)


def get(ref, out, width=3000):
    out = Path(out)
    if "loc.gov" in ref:
        url, meta = loc_best(ref)
    else:
        t = ref if ref.startswith("File:") else "File:" + urllib.parse.unquote(ref.split("File:")[-1])
        r = commons(title=t, width=width)
        if not r:
            raise SystemExit(f"not found on Commons: {t}")
        meta = r[0]
        url = standard(meta["url"], meta["size"], width)
    b = http(url)
    import cv2
    import numpy as np
    a = cv2.imdecode(np.frombuffer(b, np.uint8), cv2.IMREAD_COLOR)
    if a is None:
        raise SystemExit(f"downloaded {len(b)} bytes from {url} but it is not a readable picture")
    if a.shape[1] > width:
        a = cv2.resize(a, (width, round(a.shape[0] * width / a.shape[1])), interpolation=cv2.INTER_AREA)
    out.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(out), a, [cv2.IMWRITE_JPEG_QUALITY, 94] if out.suffix.lower() in (".jpg", ".jpeg") else [])
    cr = out.parent / "credits.json"
    c = json.loads(cr.read_text()) if cr.exists() else {}
    c[out.name] = {k: meta.get(k) for k in ("title", "date", "author", "licence", "page")}
    cr.write_text(json.dumps(c, ensure_ascii=False, indent=1))
    print(f"{out} {a.shape[1]}x{a.shape[0]}  {meta['licence']}  {meta['title'][:80]}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    a = sp.add_parser("search")
    a.add_argument("q")
    a.add_argument("--from", dest="src", default="commons", choices=("commons", "loc"))
    a.add_argument("-n", type=int, default=8)
    b = sp.add_parser("get")
    b.add_argument("ref")
    b.add_argument("out")
    b.add_argument("--width", type=int, default=3000)
    x = ap.parse_args()
    if x.cmd == "get":
        get(x.ref, x.out, x.width)
    else:
        for r in (loc(x.q, x.n) if x.src == "loc" else commons(x.q, n=x.n)):
            print(f"- {r['id']}\n  {r['title'][:110]} | {r['date'][:40]} | {r['licence'][:70]} | {r['size'] or ''}\n  {r['page']}\n  {r['about'][:160]}")
