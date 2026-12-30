"""Find and download pictures and film you may use, and keep the credit with the file.

  python -m voxkit.fetch search "New York Stock Exchange 1929" [--from commons|loc|kahn|europeana] [-n 8]
  python -m voxkit.fetch search "mongolia" --video [--from commons|archive|europeana]
  python -m voxkit.fetch look <film> sheet.jpg [--start 0] [--length 120]
  python -m voxkit.fetch get <id from the search> out.jpg [--width 3000]
  python -m voxkit.fetch get <id from the search | https link to a film file> out.mp4 --start 72 --length 12

Search prints title, date, licence, size and a page link. Look at the page before using anything: a search hit is not
proof that it shows what the script says. `look` draws a contact sheet with the time under every frame, without downloading
the film. `get` cuts the piece you ask for. It refuses film nobody has cleared until --ok says why it may be used."""
import argparse
import fcntl
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

UA = {"User-Agent": "Mozilla/5.0 (compatible; VoxAnimationKit/1.0; documentary graphics)"}
KAHN = "https://opendata.hauts-de-seine.fr/api/explore/v2.1/catalog/datasets/archives-de-la-planete/records?"
FILM = (".mp4", ".mov", ".webm", ".mkv", ".ogv", ".mpeg", ".mpg", ".avi", ".m4v")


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
                raise SystemExit(f"{urllib.parse.urlparse(url).netloc} is refusing requests from this machine for now ({e}). Try again in ten minutes, or use another --from") from None
            ra = getattr(e, 'headers', None) and e.headers.get('Retry-After')
            wait = min(180, max(3 * (i + 1), int(ra) + 2 if ra and ra.isdigit() else 0))  # the archives throttle: wait as told, never hammer
            print(f"  the archive asks to wait {wait}s", file=sys.stderr, flush=True)
            time.sleep(wait)


def ask(base, **p):
    return json.loads(http(base + urllib.parse.urlencode(p, doseq=True)))


def strip(s):
    s = re.sub(r"\s+", " ", re.sub("<[^>]+>", " ", s or "")).strip()
    s = re.sub(r"\s*date QS:\S+", "", s)  # Commons leaves machine data in its date and author fields
    return "unknown" if s.lower().startswith("unknown author") else s


# ---------------------------------------------------------------- may it be used?
ORDER = ("free", "credit", "alike", "check", "ask")
SAYS = dict(free="free to use", credit="free to use with the credit", alike="share-alike: your film would have to carry the same licence",
            check="only the uploader says it is free: find out who made it and when", ask="not cleared: ask the owner first")
CLOSED = r"rights (are )?reserved|forbidden|not in the public domain|copyrighted by|copyright (©|\(c\)|[A-Z])|permission"


def verdict(licence):
    t = str(licence or "").lower()
    if re.search(r"/inc|in copyright|reserved|forbidden|restricted|\bnc\b|by-nc|\bnd\b|-nd\b|^copyright", t) and not re.search("no known restrict|copyrighted free use", t):
        return "ask"
    if re.search(r"by-sa|share-?alike|gfdl|free art|\bfal\b", t):
        return "alike"
    if re.search(r"\bk?ogl\b|godl|open government", t):
        return "credit"
    if re.search(r"cc-?0|zero|public ?domain|domaine public|\bpdm?\b|no known (copyright )?restrict|copyrighted free use", t):
        return "free"
    return "credit" if re.search(r"\bby\b|attribution", t) else "ask"


def strictest(*licences):
    return max((l for l in licences if l), key=lambda l: ORDER.index(verdict(l)), default="")


def short(url):
    """creativecommons.org/licenses/by/4.0/ -> CC BY 4.0"""
    m = re.search(r"creativecommons\.org/(licenses|publicdomain)/([a-z-]+)(?:/([\d.]+))?", str(url))
    if not m:
        return "In copyright" if "/InC" in str(url) else strip(str(url))
    return {"zero": "CC0", "mark": "Public domain mark", "publicdomain": "Public domain"}.get(m[2], f"CC {m[2].upper()} {m[3] or ''}".strip())


# ---------------------------------------------------------------- the archives
def standard(url, size, width):
    """Wikimedia asks tools to take its standard sizes and refuses most requests for originals."""
    url = url.split("?")[0]
    w = next((w for w in (3840, 1920, 1280, 960) if w < size[0] and w <= max(width, 960) * 1.3), None)
    if not w or "/commons/" not in url or "/thumb/" in url:
        return url
    head, name = url.rsplit("/", 1)
    ext = ".jpg" if name.lower().endswith((".tif", ".tiff")) else ""
    return head.replace("/commons/", "/commons/thumb/") + f"/{name}/{'lossy-page1-' if ext else ''}{w}px-{name}{ext}"


def commons(q=None, title=None, n=8, video=False):
    p = {"action": "query", "format": "json", "prop": "imageinfo", "iiprop": "url|size|extmetadata|mime"}
    p |= {"titles": title} if title else {"generator": "search", "gsrnamespace": 6, "gsrlimit": n, "gsrsearch": f"{q} filetype:{'video' if video else 'bitmap'}"}
    out = []
    for v in sorted(ask("https://commons.wikimedia.org/w/api.php?", **p).get("query", {}).get("pages", {}).values(), key=lambda v: v.get("index", 0)):
        if "imageinfo" not in v:
            continue
        i = v["imageinfo"][0]
        m = {k: strip(x.get("value", "")) for k, x in i.get("extmetadata", {}).items() if isinstance(x.get("value"), str)}
        out.append(dict(id=v["title"], title=m.get("ObjectName") or v["title"], date=m.get("DateTimeOriginal", ""), licence=m.get("LicenseShortName", "?"), author=m.get("Artist", ""),
                        size=(i["width"], i["height"]), secs=i.get("duration"), page=i["descriptionurl"], url=i["url"], about=m.get("ImageDescription", "")[:220]))
    return out


def loc(q, n=8):
    out = []
    for r in ask("https://www.loc.gov/photos/?", q=q, fo="json", c=n).get("results", [])[:n]:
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
    return dict(url=fs[-1]["url"], title=strip(it.get("title")), date=str(it.get("date", "")), licence=strip(str(it.get("rights_advisory") or it.get("rights_information") or "see page")), author=", ".join(map(str, it.get("contributor_names", [])[:2])), page=item)


def kahn(q=None, ref=None, n=8):
    """Albert Kahn museum, colour photographs of 1909-1931 from some fifty countries. The records are in French."""
    out = []
    for r in ask(KAHN, where=f'identifiant_fakir="{ref}"' if ref else 'photo_ftp is not null and search("{}")'.format(q.replace('"', " ")), limit=min(n, 100)).get("results", []):
        f = r.get("photo_ftp") or {}
        out.append(dict(id="kahn:" + r["identifiant_fakir"], title=r.get("legende_revisee") or r.get("legende_originale_titre") or "", date=r.get("date_de_prise_de_vue") or "", licence=r.get("licence_reutilisation_1") or "",
                        author=", ".join(r.get("operateur") or []) + ", Musée départemental Albert-Kahn", size=(f.get("width"), f.get("height")), url=f.get("url"), about=r.get("lieu") or "",
                        page="https://opendata.hauts-de-seine.fr/explore/dataset/archives-de-la-planete/table/?q=" + r["identifiant_fakir"]))
    return out


def europeana(q=None, ref=None, n=8, video=False):
    """The record and the file can carry different licences, so read both and keep the stricter one."""
    key = os.environ.get("EUROPEANA_KEY", "api2demo")
    if ref:
        ids = [ref]
    else:
        ids = [r["id"] for r in ask("https://api.europeana.eu/record/v2/search.json?", wskey=key, query=q, qf="TYPE:" + ("VIDEO" if video else "IMAGE"), rows=n).get("items", [])]

    def one(i):
        o = ask(f"https://api.europeana.eu/record/v2{i}.json?", wskey=key)["object"]
        val = lambda d, *langs: strip(" ".join(next((d[l] for l in (*langs, *d) if l in d), []))) if d else ""
        a, pr = o["aggregations"][0], o.get("proxies", [])
        first = lambda k: next((val(p[k], "en", "def") for p in pr if p.get(k)), "")
        u = a.get("edmIsShownBy") or ""
        file = next((w for w in a.get("webResources", []) if w["about"] == u), {})
        w, h = file.get("ebucoreWidth"), file.get("ebucoreHeight")
        return dict(id="europeana:" + i, title=first("dcTitle"), date=first("dctermsCreated") or first("dcDate"), licence=short(strictest(val(a.get("edmRights")), val(file.get("webResourceEdmRights")))),
                    author=", ".join(filter(None, (first("dcCreator"), val(a.get("edmDataProvider"))))), size=(w, h) if w else None, secs=int(file.get("ebucoreDuration") or 0) / 1000 or None, page=a.get("edmIsShownAt") or "",
                    url=u, about=first("dcDescription")[:220] + ("" if not video or u.lower().endswith(FILM) else " [the archive shows this film on its page but gives no file]"))
    with ThreadPoolExecutor(4) as ex:
        return list(ex.map(one, ids))


def archive(q=None, ref=None, n=8):
    """Internet Archive. Anybody can upload there and tick "public domain", so a free licence is only a claim."""
    if ref:
        d = json.loads(http("https://archive.org/metadata/" + ref))
        if not d.get("metadata"):
            raise SystemExit(f"not found on the Internet Archive: {ref}")
        docs = [d["metadata"]]
        fs = [f for f in d["files"] if f["name"].lower().endswith(FILM)]
        # Ogg and MPEG files cannot be read from the middle over the network, so they come last
        fs.sort(key=lambda f: (not f["name"].lower().endswith((".ogv", ".avi", ".mpg", ".mpeg")), int(f.get("height") or 0), f["name"].lower().endswith(".mp4"), int(f.get("size") or 0)))
    else:
        junk = " ".join(f"AND -collection:{c}" for c in ("tvarchive", "TV*", "podcasts*", "mirrortube", "altcensored", "social-media-video", "gamevideos", "deemphasize"))
        docs = ask("https://archive.org/advancedsearch.php?", q=f"(title:({q})^6 OR subject:({q})^3 OR description:({q})) AND mediatype:movies {junk}", rows=n, output="json",
                   **{"fl[]": ["identifier", "title", "date", "creator", "licenseurl", "rights", "description"]})["response"]["docs"]
        fs = []
    out = []
    for m in docs:
        m = {k: strip(" ".join(v) if isinstance(v, list) else str(v)) for k, v in m.items()}
        closed = re.search(CLOSED, m.get("rights", "") + " " + m.get("description", ""), re.I)
        lic = "Rights reserved, see the page" if closed else "Uploader says: " + short(m["licenseurl"]) if m.get("licenseurl") else m.get("rights") or "none given"
        f = fs[-1] if fs else {}
        link = lambda x: x and f"https://archive.org/download/{ref}/{urllib.parse.quote(x['name'])}"
        small = next((x for x in fs if x["name"].lower().endswith(".mp4") and int(x.get("height") or 0) >= 200), f)  # enough for a contact sheet
        out.append(dict(id="archive:" + m["identifier"], title=m.get("title", ""), date=m.get("date", "")[:10], licence=lic, author=m.get("creator", ""), size=(int(f["width"]), int(f["height"])) if f.get("width") else None,
                        page="https://archive.org/details/" + m["identifier"], about=m.get("description", "")[:220], why="check" if lic.startswith("Uploader") and verdict(lic) != "ask" else "ask",
                        url=link(f), small=link(small)))
    return out


def find(ref):
    """Everything known about one picture or film."""
    kind, _, rest = ref.partition(":")
    if "loc.gov" in ref:
        return loc_best(ref)
    if kind in ("kahn", "europeana", "archive") or "archive.org/details/" in ref:
        fn = globals()[kind] if kind in ("kahn", "europeana", "archive") else archive
        r = fn(ref=rest if fn is not archive or kind == "archive" else ref.split("/details/")[1].split("/")[0].split("?")[0])
    elif ref.startswith("https://") and "File:" not in ref:
        r = [dict(url=ref, title=Path(urllib.parse.urlparse(ref).path).name, date="", author="", licence="none given", page=ref)]
    else:
        r = commons(title=ref if ref.startswith("File:") else "File:" + urllib.parse.unquote(ref.split("File:")[-1]))
    if not r:
        raise SystemExit(f"not found: {ref}")
    return r[0]


# ---------------------------------------------------------------- download
def ff(*a, wait=600):
    try:
        return subprocess.run(a, check=True, capture_output=True, timeout=wait).stdout
    except subprocess.TimeoutExpired:
        raise SystemExit(f"the archive's server is too slow: no answer in {wait}s. Try again later, or download the whole film from its page") from None
    except subprocess.CalledProcessError as e:
        raise OSError(e.stderr.decode(errors="replace").strip()[-300:]) from None


def seconds(url):
    return float(ff("ffprobe", "-v", "error", *remote(url), "-show_entries", "format=duration", "-of", "csv=p=0", url))


def remote(url):
    return ["-user_agent", UA["User-Agent"]] if url.startswith("http") else []


def film_url(m, key="url"):
    if not (m.get(key) or m.get("url") or "").split("?")[0].lower().endswith(FILM):
        raise SystemExit(f"there is no film file to download here. Watch it on its page and ask the archive for a copy: {m.get('page')}")
    u = m.get(key) or m["url"]
    try:  # follow the redirect once, not again for every frame
        with urllib.request.urlopen(urllib.request.Request(u, headers=UA | {"Range": "bytes=0-1"}), timeout=60) as r:
            return r.geturl()
    except OSError:
        return u


def look(ref, out, start=0., length=None, n=20):
    """Contact sheet: n frames read straight from the archive's server, each with its time."""
    import cv2
    import numpy as np
    u = ref if Path(ref).is_file() else film_url(find(ref), "small")
    end = min(seconds(u), start + length if length else 1e9)
    ts = [start + (end - start) * (i + .5) / n for i in range(n)]

    wide = end - start > 12 * n  # an overview: take the nearest keyframe, which needs far less data, and print its true time

    def one(t):
        cmd = ["ffmpeg", "-v", "info", "-nostats", *remote(u), "-copyts", *(["-noaccurate_seek"] if wide else []), "-ss", f"{t:.2f}", "-i", u, "-frames:v", "1", "-vf", "showinfo,scale=480:-2", "-f", "image2pipe", "-c:v", "png", "-"]
        try:
            r = subprocess.run(cmd, capture_output=True, timeout=25)
            at = re.search(rb"pts_time:\s*([\d.]+)", r.stderr)
            return cv2.imdecode(np.frombuffer(r.stdout, np.uint8), 1), float(at[1]) if at and wide else t
        except (subprocess.TimeoutExpired, cv2.error):
            return None, t  # one unreadable frame stays black
    with ThreadPoolExecutor(4) as ex:
        im, ts = zip(*ex.map(one, ts))
    h = next((a.shape[0] for a in im if a is not None), 0)
    if not h:
        raise SystemExit(f"no frame could be read from {u}")
    im = [cv2.putText(cv2.copyMakeBorder(np.zeros((h, 480, 3), np.uint8) if a is None else a, 0, 36, 0, 0, cv2.BORDER_CONSTANT), f"{t:.1f}", (12, h + 28), 0, .8, (255, 255, 255), 2, cv2.LINE_AA) for a, t in zip(im, ts)]
    im += [np.zeros_like(im[0])] * (-len(im) % 5)
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(out), np.vstack([np.hstack(im[i:i + 5]) for i in range(0, len(im), 5)]))
    print(f"{out}  {start:.0f}-{end:.0f}s, a frame every {(end - start) / n:.1f}s. The number under a frame is the value for --start")


def get(ref, out, width=3000, start=0., length=20., ok=None, **own):
    import cv2
    import numpy as np
    out = Path(out)
    m = find(ref)
    m |= {k: v for k, v in own.items() if v}  # title, author and page of a direct link
    may = m.get("why") or verdict(m["licence"])
    film = out.suffix.lower() in FILM
    if may in ("check", "ask") and not ok and (film or "loc.gov" not in ref):
        raise SystemExit(f"stopped: {SAYS[may]}.\n  licence: {m['licence']}\n  page: {m['page']}\nWhen that is settled, run it again with --ok \"why it may be used\"; the reason is kept with the credit.")
    out.parent.mkdir(parents=True, exist_ok=True)
    if film:
        u = film_url(m)
        ff("ffmpeg", "-v", "error", "-y", *remote(u), "-ss", str(start), "-i", u, "-t", str(length), "-an", "-vf", "scale='min(1920,iw)':-2", "-c:v", "libx264", "-crf", "16", "-preset", "fast", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out))
        w, h, d = ff("ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height:format=duration", "-of", "csv=p=0:nk=1", str(out)).decode().replace("\n", ",").split(",")[:3]
        size, m["cut"] = f"{w}x{h} {float(d):.1f}s", f"{start:g}-{start + float(d):g}s of the original"
    else:
        b = http(standard(m["url"], m["size"], width) if m.get("size") and "/commons/" in m["url"] else m["url"])
        a = cv2.imdecode(np.frombuffer(b, np.uint8), cv2.IMREAD_COLOR)
        if a is None:
            raise SystemExit(f"downloaded {len(b)} bytes from {m['url']} but it is not a readable picture")
        if a.shape[1] > width:
            a = cv2.resize(a, (width, round(a.shape[0] * width / a.shape[1])), interpolation=cv2.INTER_AREA)
        cv2.imwrite(str(out), a, [cv2.IMWRITE_JPEG_QUALITY, 94] if out.suffix.lower() in (".jpg", ".jpeg") else [])
        size = f"{a.shape[1]}x{a.shape[0]}"
    with open(out.parent / "credits.json", "a+", encoding="utf-8") as cr:
        fcntl.flock(cr, fcntl.LOCK_EX)  # two downloads at once must not lose each other's credit
        cr.seek(0)
        c = json.loads(cr.read() or "{}")
        c[out.name] = {k: m.get(k) for k in ("title", "date", "author", "licence", "page")} | {k: v for k, v in dict(cut=m.get("cut"), cleared=ok).items() if v}
        cr.truncate(0)
        cr.write(json.dumps(c, ensure_ascii=False, indent=1))
    print(f"{out} {size}  {m['licence']} ({ok or SAYS[may]})  {m['title'][:80]}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    a = sp.add_parser("search")
    a.add_argument("q")
    a.add_argument("--from", dest="src", default="commons", choices=("commons", "loc", "kahn", "europeana", "archive"))
    a.add_argument("--video", action="store_true")
    a.add_argument("-n", type=int, default=8)
    b = sp.add_parser("get")
    b.add_argument("ref")
    b.add_argument("out")
    b.add_argument("--width", type=int, default=3000)
    b.add_argument("--start", type=float, default=0.)
    b.add_argument("--length", type=float, default=20.)
    b.add_argument("--ok", help="why this may be used, when the archive itself does not say it is free")
    b.add_argument("--credit", help="who made it, for a direct link")
    b.add_argument("--page", help="the page it came from, for a direct link")
    b.add_argument("--title", help="what it shows, for a direct link")
    c = sp.add_parser("look")
    c.add_argument("ref")
    c.add_argument("out")
    c.add_argument("--start", type=float, default=0.)
    c.add_argument("--length", type=float)
    x = ap.parse_args()
    if x.cmd == "get":
        get(x.ref, x.out, x.width, x.start, x.length, x.ok, author=x.credit, page=x.page, title=x.title)
    elif x.cmd == "look":
        look(x.ref, x.out, x.start, x.length)
    else:
        if x.video and x.src in ("loc", "kahn"):
            ap.error(f"--from {x.src} has pictures only. Film: commons, archive or europeana")
        rs = {"commons": lambda: commons(x.q, n=x.n, video=x.video), "loc": lambda: loc(x.q, x.n), "kahn": lambda: kahn(x.q, n=x.n), "europeana": lambda: europeana(x.q, n=x.n, video=x.video), "archive": lambda: archive(x.q, n=x.n)}[x.src]()
        for r in rs:
            z = "x".join(map(str, r["size"])) if r.get("size") else ""
            may = r.get("why") or verdict(r["licence"])
            print(f"- {r['id']}\n  {r['title'][:110]} | {r['date'][:40]} | {z}{' %.0fs' % r['secs'] if r.get('secs') else ''}\n  {r['licence'][:70]}: {'read the page' if r['licence'] == 'see page' else SAYS[may]}\n  {r['page']}\n  {r['about'][:200]}")
        if not rs:
            print("nothing found. Try the name in the archive's own language (kahn is French) or a wider word")
