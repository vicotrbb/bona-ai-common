"""BibTeX parsing and lookups in public scholarly indexes. Standard library only.

Adapted from the `lab` plugin of daedalus-ai-common (labcore.py, indexes.py, refs.py),
Copyright Daedalus, Apache-2.0: https://github.com/Daedalus-Holdings/daedalus-ai-common
Changed here: every author is compared and not only the first, retractions are looked up,
"unreachable" is kept apart from "not found", and entries carry the DOI in `note` because
IEEEtran.bst drops the `doi` field.

Requests carry the query and a generic client string. Nothing about the paper or its author.
"""
import contextlib, fcntl, os, tempfile
from concurrent import futures
import hashlib, html, json, re, time, unicodedata, urllib.error, urllib.parse, urllib.request
import xml.etree.ElementTree as ET
from difflib import SequenceMatcher

AGENT = "bona-paper-references/1"
SPACING = {"export.arxiv.org": 3.0, "api.crossref.org": 1.0}  # seconds between calls, per host
COOL_OFF = 30.0
ATOM = "{http://www.w3.org/2005/Atom}"


class Unreachable(Exception):
    """An index did not answer. Never evidence that a work does not exist."""


# ---------------------------------------------------------------- text

def fold(text):
    """A title or name as lowercase ASCII words, for comparison."""
    text = re.sub(r"\\(?:[\"'`^~=.]|[cvuHkdbrt](?=[{\s]))\s*", "", text)
    text = re.sub(r"\\[A-Za-z]+\s*|\\.", " ", text).replace("{", "").replace("}", "")
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text.lower()).split())


def same_title(a, b):
    ratio = lambda x, y: SequenceMatcher(None, fold(x), fold(y), autojunk=False).ratio()
    if ratio(a, b) >= 0.9:
        return True
    # One side often holds only the part before the colon.
    for full, other in ((a, b), (b, a)):
        main = full.split(":", 1)[0]
        if main != full and len(fold(main)) >= 12 and ratio(main, other) >= 0.97:
            return True
    return False


def clean(value):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", "", str(value or ""))).split())


def find_doi(value):
    m = re.search(r"10\.\d{4,9}/[^\s\"<>{}]+", value or "")
    return m.group().rstrip(".,;").lower() if m else None


def find_arxiv(value, marker=True):
    if marker and "arxiv" not in (value or "").lower():
        return None
    m = re.search(r"(?<![\d.])(\d{4}\.\d{4,5}|[a-z-]+(?:\.[A-Z]{2})?/\d{7})(?:v\d+)?(?!\d)", value or "")
    return m.group(1) if m else None


# ---------------------------------------------------------------- BibTeX

def _balanced(text, start):
    """The text up to the brace that closes one opened before `start`, and the index after it."""
    depth, i = 1, start
    while i < len(text):
        if text[i] == "\\":
            i += 2
            continue
        depth += {"{": 1, "}": -1}.get(text[i], 0)
        if depth == 0:
            return text[start:i], i + 1
        i += 1
    return None, len(text)


def _fields(body):
    fields, i = {}, 0
    while m := re.compile(r"\s*,?\s*([A-Za-z][\w-]*)\s*=\s*").match(body, i):
        i, parts = m.end(), []
        while i < len(body):
            if body[i] == "{":
                value, i = _balanced(body, i + 1)
                if value is None:
                    return fields
            elif body[i] == '"':
                end, depth = i + 1, 0
                while end < len(body) and (body[end] != '"' or depth):
                    depth += {"{": 1, "}": -1}.get(body[end], 0)
                    end += 2 if body[end] == "\\" else 1
                value, i = body[i + 1:end], end + 1
            elif bare := re.match(r"[^,#\s]+", body[i:]):
                value, i = bare.group(), i + bare.end()
            else:
                break
            parts.append(value)
            joiner = re.match(r"\s*#\s*", body[i:])
            if not joiner:
                break
            i += joiner.end()
        fields[m.group(1).lower()] = " ".join("".join(parts).split())
    return fields


def parse_bib(text):
    """{key: fields}, plus `_kind`. Malformed entries are skipped, not guessed at."""
    entries, i = {}, 0
    while m := re.compile(r"@\s*([A-Za-z]+)\s*\{").search(text, i):
        body, i = _balanced(text, m.end())
        if body is None:
            break
        key, _, rest = body.partition(",")
        if m.group(1).lower() in ("comment", "preamble", "string", "ieeetranbstctl") or not rest:
            continue
        entries[key.strip()] = {**_fields(rest), "_kind": m.group(1).lower()}
    return entries


def identifiers(entry):
    doi = find_doi(entry.get("doi")) or find_doi(entry.get("note")) or find_doi(entry.get("url"))
    arxiv = None
    if entry.get("archiveprefix", "arxiv").lower() == "arxiv":
        arxiv = find_arxiv(entry.get("eprint"), marker=False)
    for name in ("howpublished", "journal", "url", "note"):
        arxiv = arxiv or find_arxiv(entry.get(name))
    if doi and doi.startswith("10.48550/arxiv."):
        doi, arxiv = None, doi.removeprefix("10.48550/arxiv.")
    return doi, arxiv


def year_of(entry):
    m = re.search(r"\d{4}", entry.get("year", "") or entry.get("date", ""))
    return int(m.group()) if m else None


def families(entry):
    """Family names of the listed authors, and whether the list ends in `others`."""
    people = [p.strip() for p in re.split(r"\s+and\s+", entry.get("author", "")) if p.strip()]
    names = [p for p in people if p.lower() != "others"]
    return [n.split(",")[0] if "," in n else n.strip("{}").split()[-1] for n in names], len(names) < len(people)


def fingerprint(entry):
    parts = [fold(entry.get(k, "")) for k in ("title", "author")] + [str(year_of(entry)), *map(str, identifiers(entry))]
    return hashlib.sha256("\x1f".join(parts).encode()).hexdigest()


# ---------------------------------------------------------------- indexes

def get(url, accept="application/json", wait=True):
    """The body, or None for 404. Raises Unreachable for everything else.

    After a 429 every process here leaves that host alone for COOL_OFF seconds.
    A lookup waits that out; a search (wait=False) goes on without the index.
    """
    host = urllib.parse.urlsplit(url).netloc
    request = urllib.request.Request(url, headers={"User-Agent": AGENT, "Accept": accept})
    if host == "api.openalex.org" and os.environ.get("OPENALEX_API_KEY"):
        request.add_unredirected_header("Authorization", f"Bearer {os.environ['OPENALEX_API_KEY']}")
    for last in (False, False, True):
        with _turn(host, wait) as stamp:
            pause = SPACING.get(host, 0)
            try:
                with urllib.request.urlopen(request, timeout=20) as response:
                    return response.read(8 << 20)
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    return None
                if e.code == 429:
                    pause = COOL_OFF
                    if (e.headers.get("Retry-After") or "").isdigit() and int(e.headers["Retry-After"]) > 120:
                        hint = ". Set OPENALEX_API_KEY (free) for your own budget" if "openalex" in host else ""
                        raise Unreachable(f"{host}: today's free budget is used up{hint}")
                if e.code != 429 or last or not wait:
                    raise Unreachable(f"{host}: HTTP {e.code}")
            except OSError as e:
                raise Unreachable(f"{host}: {getattr(e, 'reason', e)}")
            finally:
                os.utime(stamp, (0, time.time() + pause))


@contextlib.contextmanager
def _turn(host, wait):
    """One request at a time for the hosts in SPACING, across processes. The file's mtime is when the next one may start."""
    path = os.path.join(tempfile.gettempdir(), f"paper-{os.getuid()}-{host}.lock")
    with open(path, "a") as f:
        while True:
            left = os.stat(path).st_mtime - time.time()
            if left > 5 and not wait:
                raise Unreachable(f"{host}: rate limited, try again in {left:.0f} s")
            try:
                if host in SPACING:
                    fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                time.sleep(0.1)
        time.sleep(min(COOL_OFF, max(0, os.stat(path).st_mtime - time.time())))
        yield path


def get_json(url):
    body = get(url)
    try:
        return None if body is None else json.loads(body)
    except ValueError:
        raise Unreachable(f"{urllib.parse.urlsplit(url).netloc}: did not answer with data")


def quote(value):
    return urllib.parse.quote(value, safe="")


def _crossref(item):
    title = clean((item.get("title") or [""])[0])
    sub = clean((item.get("subtitle") or [""])[0])
    if sub and sub.lower() not in title.lower():
        title = f"{title}: {sub}"
    issued = ((item.get("issued") or {}).get("date-parts") or [[None]])[0]
    updates = {str(u.get("type", "")).lower() for u in item.get("updated-by") or []}
    return {"index": "crossref", "id": str(item.get("DOI", "")).lower(), "title": title,
            "year": issued[0] if issued else None, "updates": sorted(updates), "raw": item,
            "authors": [clean(p.get("family") or p.get("name")) for p in item.get("author") or []]}


def by_doi(doi):
    if data := get_json(f"https://api.crossref.org/works/{quote(doi)}"):
        return _crossref(data["message"])
    data = get_json(f"https://api.datacite.org/dois/{quote(doi)}")
    a = ((data or {}).get("data") or {}).get("attributes") or {}
    if not a.get("titles"):
        return None
    return {"index": "datacite", "id": doi, "title": clean(a["titles"][0].get("title")),
            "year": a.get("publicationYear"), "updates": [],
            "authors": [clean(c.get("familyName") or c.get("name")) for c in a.get("creators") or []]}


def _arxiv(url, wait=True):
    body = get(url, "application/atom+xml", wait)
    try:
        feed = ET.fromstring(body or b"<feed/>")
    except ET.ParseError:
        raise Unreachable("export.arxiv.org: did not answer with a feed")
    out = []
    for e in feed.findall(f"{ATOM}entry"):
        m = re.search(r"abs/(.+?)(?:v\d+)?$", e.findtext(f"{ATOM}id") or "")
        if m:
            out.append({"index": "arxiv", "id": m.group(1), "title": clean(e.findtext(f"{ATOM}title")),
                        "year": int((e.findtext(f"{ATOM}published") or "0")[:4]), "updates": [],
                        "authors": [clean(a.findtext(f"{ATOM}name")) for a in e.findall(f"{ATOM}author")]})
    return out


def by_arxiv(identifier):
    found = _arxiv(f"https://export.arxiv.org/api/query?id_list={quote(identifier)}")
    return found[0] if found else None


def _openalex(url):
    data = get_json(url) or {}
    rows = data.get("results", [data] if data.get("title") else [])
    return [{"index": "openalex", "id": (w.get("doi") or w.get("id") or "").removeprefix("https://doi.org/"),
             "title": clean(w.get("title")), "year": w.get("publication_year"),
             "updates": ["retraction"] if w.get("is_retracted") else [], "cited_by": w.get("cited_by_count"),
             "authors": [clean((a.get("author") or {}).get("display_name")) for a in w.get("authorships") or []]}
            for w in rows]


OA = "https://api.openalex.org/works"
OA_FIELDS = "select=id,doi,title,publication_year,authorships,is_retracted,cited_by_count"


def search(query, rows=15, year_from=None):
    """Works from OpenAlex, Crossref and arXiv, and the indexes that did not answer."""
    since = f"&filter=from_publication_date:{year_from}-01-01" if year_from else ""
    crossref_since = f"&filter=from-pub-date:{year_from}" if year_from else ""
    terms = "+AND+".join(f"all:{quote(w)}" for w in query.split())
    calls = {
        "openalex": lambda: _openalex(f"{OA}?search={quote(query)}&per-page={rows}&{OA_FIELDS}{since}"),
        "crossref": lambda: [_crossref(i) for i in (get_json(
            f"https://api.crossref.org/works?query.bibliographic={quote(query)}&rows={rows}{crossref_since}")
            or {"message": {"items": []}})["message"]["items"]],
        "arxiv": lambda: [w for w in _arxiv(
            f"https://export.arxiv.org/api/query?search_query={terms}&max_results={rows}", wait=False)
            if not year_from or w["year"] >= year_from],
    }
    found, silent = [], {}
    with futures.ThreadPoolExecutor() as pool:
        for name, job in [(name, pool.submit(call)) for name, call in calls.items()]:
            try:
                found += [{**w, "rank": i} for i, w in enumerate(job.result()) if w["title"]]
            except Unreachable as e:
                silent[name] = str(e)
    return found, silent


# ---------------------------------------------------------------- checking one entry

def differences(entry, work):
    """What the entry says that the index record does not."""
    out = []
    if not same_title(entry.get("title", ""), work["title"]):
        out.append(f"title: the record says {work['title']!r}")
    if year_of(entry) and work["year"] and abs(year_of(entry) - int(work["year"])) > 1:
        out.append(f"year: the record says {work['year']}")
    listed, others = families(entry)
    known = [set(fold(a).split()) for a in work["authors"]]
    if known:
        wrong = [n for n in listed if not any(set(fold(n).split()) <= k for k in known)]
        if wrong:
            out.append(f"authors not in the record: {', '.join(wrong)}")
        elif not others and len(listed) != len(known):
            out.append(f"authors: {len(listed)} listed, {len(known)} in the record")
    return out


def resolve(entry):
    """Look one entry up. Status: verified, mismatch, not-found, retracted, concern or unreachable."""
    doi, arxiv = identifiers(entry)
    record = {"fingerprint": fingerprint(entry), "checked_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    try:
        if doi or arxiv:
            work = by_doi(doi) if doi else by_arxiv(arxiv)
            if work is None:
                return {**record, "status": "not-found", "notes": [f"no index has {doi or 'arXiv:' + arxiv}"]}
            confirmed, notes = [work], differences(entry, work)
        else:
            # Without an identifier a top hit proves nothing, so two indexes have to agree.
            found, silent = search(entry.get("title", ""), rows=5)
            matches = {w["index"]: w for w in found if not differences(entry, w)}
            confirmed = list(matches.values())
            if len(confirmed) < 2:
                near = [f"{w['index']} has {w['id']}: {'; '.join(differences(entry, w))}" for w in found
                        if same_title(entry.get("title", ""), w["title"]) and differences(entry, w)]
                status = "unreachable" if silent else "mismatch" if near else "not-found"
                return {**record, "status": status, "notes": near + list(silent.values()) +
                        [f"{len(confirmed)} of 2 indexes agree; add a DOI or arXiv id"]}
            notes = []
        updates = {u for w in confirmed for u in w["updates"]}
        if doi:
            updates |= {u for w in _openalex(f"{OA}/doi:{quote(doi)}?{OA_FIELDS}") for u in w["updates"]}
    except Unreachable as e:
        return {**record, "status": "unreachable", "notes": [str(e)]}
    status = "mismatch" if notes else "verified"
    if updates & {"retraction", "withdrawal", "removal"}:
        status, notes = "retracted", [*notes, "the work was retracted or withdrawn"]
    elif updates & {"expression_of_concern", "partial_retraction"}:
        status, notes = "concern", [*notes, f"the record carries: {', '.join(sorted(updates))}"]
    return {**record, "status": status, "notes": notes, "found_in": [f"{w['index']}:{w['id']}" for w in confirmed]}


KINDS = {"journal-article": "article", "proceedings-article": "inproceedings", "book": "book", "monograph": "book",
         "book-chapter": "incollection", "dissertation": "phdthesis", "report": "techreport"}


def bib_entry(identifier, taken):
    """(key, BibTeX) built from the index record, or None when no index has it."""
    doi = find_doi(identifier)
    arxiv = None if doi else find_arxiv(identifier, marker=False)  # a DOI can hold digits shaped like an arXiv id
    if doi and doi.startswith("10.48550/arxiv."):
        arxiv, doi = doi.removeprefix("10.48550/arxiv."), None
    work = by_doi(doi) if doi else by_arxiv(arxiv) if arxiv else None
    if not work or not work["title"]:
        return None
    raw = work.get("raw", {})
    people = raw.get("author") or []
    if people:
        authors = [", ".join(filter(None, (p.get("family"), p.get("given")))) or p.get("name", "") for p in people]
    elif doi:
        authors = work["authors"]
    else:
        authors = [", ".join(reversed(n.rsplit(" ", 1))) for n in work["authors"]]
    kind = KINDS.get(raw.get("type"), "misc")
    venue = clean((raw.get("container-title") or [""])[0])
    fields = {"author": " and ".join(authors), "title": f"{{{work['title']}}}",
              "journal": venue if kind == "article" else "",
              "booktitle": venue if kind in ("inproceedings", "incollection") else "",
              "volume": raw.get("volume"), "number": raw.get("issue"),
              "pages": str(raw.get("page") or "").replace("-", "--"), "publisher": raw.get("publisher"),
              "year": work["year"], "doi": doi, "note": f"doi: {doi}" if doi else "",
              "eprint": arxiv, "archiveprefix": "arXiv" if arxiv else "",
              "howpublished": f"arXiv:{arxiv}" if arxiv else ""}
    first = fold(authors[0].split(",")[0]).replace(" ", "") if authors else "anon"
    word = next((w for w in fold(work["title"]).split() if len(w) > 3), "")
    key = base = f"{first}{work['year'] or ''}{word}"
    n = 1
    while key in taken:
        n += 1
        key = f"{base}{n}"
    escape = lambda name, v: str(v) if name == "doi" else re.sub(r"(?<!\\)([&%#_])", r"\\\1", str(v))
    body = "".join(f"  {name} = {{{escape(name, v)}}},\n" for name, v in fields.items() if v)
    return key, f"@{kind}{{{key},\n{body}}}\n"
