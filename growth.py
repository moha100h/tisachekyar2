import hashlib, json, re, secrets, time, datetime as dt, os, logging
from urllib.parse import urlsplit, quote
from zoneinfo import ZoneInfo
from pathlib import Path
import requests
from academy import additions, TOOLS, HUBS


def migrate(c, rows, now):
    for ddl in [
        "prefs(k text primary key,v text)",
        "delivery(url text primary key,fingerprint text,tries int,due int)",
        "receipts(at int,code int,n int,sample text)",
        "decision(src text,dst text,approved int,primary key(src,dst))",
        "inspected(url text primary key,at int,result text)",
        "miss(path text primary key,n int,at int)",
        "vitals(at int,name text,value real)",
    ]:
        c.execute("create table if not exists " + ddl)
    c.execute("insert or ignore into prefs values('key',?)", (secrets.token_hex(20),))
    extra = additions(rows)
    if not pref(c, "v320"):
        for k, p in extra.items():
            old = c.execute("select doc,rev from pages where k=?", (k,)).fetchone()
            if old:
                if k not in rows:
                    continue
                actual = json.loads(old[0])
                base = rows[k]
                if k == "home":
                    for f in ("title", "desc", "seo"):
                        if actual.get(f) == base[f]:
                            actual[f] = p[f]
                    p = actual
                elif (
                    any(actual.get(n) != base.get(n) for n in ("title", "body", "desc"))
                    or old[1] != 1
                ):
                    continue
                else:
                    p = {**actual, **{n: v for n, v in p.items() if v != base.get(n)}}
                c.execute(
                    "insert into history select k,rev,doc,modified from pages where k=?",
                    (k,),
                )
                c.execute(
                    "update pages set doc=?,modified=?,rev=rev+1 where k=?",
                    (json.dumps(p, ensure_ascii=False), now, k),
                )
            elif (
                k not in rows
                and not c.execute("select 1 from links where src=?", (k,)).fetchone()
            ):
                c.execute(
                    "insert into pages values(?,?,?,?,1)",
                    (k, json.dumps(p, ensure_ascii=False), now, now),
                )
        save(c, "v320", "1")
    rows.update(extra)


def pref(c, k):
    x = c.execute("select v from prefs where k=?", (k,)).fetchone()
    return x[0] if x else ""


def save(c, k, v):
    c.execute("insert or replace into prefs values(?,?)", (k, v))


def public(items):
    return {k: v for k, v in items.items() if v["kind"] != "faq" and k != "demo"}


def targets(c, k, items):
    return [
        items[d]
        for d, in c.execute("select dst from decision where src=? and approved=1", (k,))
        if d in items and items[d]["kind"] != "faq" and d != "demo"
    ]


def suggest(c, items):
    def words(s):
        return set(re.findall(r"[آ-ی]{3,}", s)) - set(
            "برای این است های کنید اگر یک شود دیگر وارد چک تیسا".split()
        )

    choices = dict(((a, b), v) for a, b, v in c.execute("select * from decision"))
    names = {k: words(v["title"] + " " + v.get("focus", "")) for k, v in items.items()}
    for a, p in items.items():
        if p["kind"] != "post":
            continue
        terms = words(p["body"] + " " + p["desc"])
        s = []
        for b, v in items.items():
            if a == b or b in (
                "home",
                "blog",
                "tools",
                "guide",
                "demo",
                "contact",
                "terms",
                "privacy",
                "about",
                "faq",
                "industries",
                "features",
                "learn/" + p.get("hub", ""),
                "tools/" + p.get("tool", ""),
                "check-management",
                "check-reminder",
                "print-reports",
            ):
                continue
            common = (names[a] | terms) & names[b]
            score = (
                3 * len(names[a] & names[b])
                + len(common)
                + int(bool(p.get("hub")) and p.get("hub") == v.get("hub")) * 4
            )
            if score:
                s.append((score, b, "، ".join(sorted(common)[:4]) or "خوشه مشترک"))
        for _, b, why in sorted(s, reverse=True)[:3]:
            if (a, b) not in choices:
                yield a, b, why


def dashboard(c, items):
    data = public(items)
    host = urlsplit(os.getenv("BASE_URL", "")).hostname or ""
    metrics = {}
    for name, goal in [("LCP", 2500), ("INP", 200), ("CLS", 0.1), ("TTFB", 800)]:
        vals = [
            v
            for v, in c.execute(
                "select value from vitals where name=? and at>? order by value",
                (name, int(time.time()) - 28 * 86400),
            )
        ]
        metrics[name] = (
            round(vals[(3 * len(vals) - 1) // 4], 3) if vals else None,
            len(vals),
            goal,
        )
    return dict(
        live=data,
        metrics=metrics,
        ready=eligible(host),
        suggestions=list(suggest(c, data)),
        choices=list(c.execute("select * from decision")),
        queue=c.execute("select count(*) from delivery where due>0").fetchone()[0],
        logs=list(c.execute("select * from receipts order by rowid desc limit 20")),
        report=json.loads(pref(c, "report") or "{}"),
        error=pref(c, "error"),
        inspections=list(c.execute("select * from inspected order by at desc")),
        miss=list(c.execute("select * from miss order by n desc limit 30")),
    )


def eligible(host):
    return bool(
        re.fullmatch("[a-z0-9.-]+[.][a-z]{2,}", host)
        and not host.endswith((".test", ".invalid", ".example", ".local"))
        and os.getenv("BASE_URL", "").startswith("https://")
        and os.getenv("INDEXNOW", "1") != "0"
    )


def sync(m, now):
    host = urlsplit(m.site).hostname
    if not host or not eligible(host):
        return
    with m.conn() as c:
        c.execute("begin immediate")
        key = pref(c, "key")
        allpages = m.docs(c)
        pages = public(allpages)
        old = dict(c.execute("select url,fingerprint from delivery"))
        status = {}
        for k, v in pages.items():
            deps = [(r["key"], r["title"]) for r in targets(c, k, pages)]
            if k in ("home", "faq", "blog"):
                deps += [
                    (s, d["title"], d["desc"])
                    for s, d in allpages.items()
                    if d["kind"]
                    in (
                        ["faq"]
                        if k == "faq"
                        else ["post"] if k == "blog" else ["faq", "post"]
                    )
                ]
            if k.startswith("learn/"):
                deps += [
                    (s, d["title"]) for s, d in pages.items() if d.get("hub") == k[6:]
                ]
            if k == "tools":
                deps += [
                    (s, d["title"]) for s, d in pages.items() if s.startswith("tools/")
                ]
            if k in ("about", "trust", "contact", "privacy"):
                deps.append(
                    (pages["home"].get("owner", ""), pages["home"].get("contact", ""))
                )
            obj = [
                {
                    n: value
                    for n, value in v.items()
                    if n not in ("modified", "rev", "at", "focus")
                },
                deps,
            ]
            status[m.site + m.path(k)] = hashlib.sha256(
                json.dumps(obj, sort_keys=True).encode()
            ).hexdigest()
        for a, b in c.execute("select * from links"):
            if b in pages and re.fullmatch("(blog|for)/[a-z0-9-]+", a):
                status[m.site + "/" + a] = "redirect:" + b
        for url in old:
            if url.startswith(m.site + "/"):
                status.setdefault(url, "gone")
            else:
                c.execute("delete from delivery where url=?", (url,))
        for url, h in status.items():
            if old.get(url) != h:
                c.execute(
                    "insert or replace into delivery values(?,?,0,?)", (url, h, now)
                )
        batch = list(
            c.execute(
                "select url,fingerprint,tries from delivery where due between 1 and ? order by due limit 100",
                (now,),
            )
        )
        if not batch:
            return
        c.executemany(
            "update delivery set due=? where url=?", [(now + 180, x[0]) for x in batch]
        )
    try:
        code = requests.post(
            "https://api.indexnow.org/indexnow",
            json=dict(
                host=host,
                key=key,
                keyLocation=m.site + "/" + key + ".txt",
                urlList=[x[0] for x in batch],
            ),
            timeout=12,
            allow_redirects=False,
        ).status_code
    except requests.RequestException:
        code = 0
    with m.conn() as c:
        for url, h, n in batch:
            delay = (
                0
                if code in (200, 202)
                else now + min(86400, (3600 if code == 429 else 300) * 2 ** min(n, 9))
            )
            c.execute(
                "update delivery set due=?,tries=tries+1 where url=? and fingerprint=?",
                (delay, url, h),
            )
        c.execute(
            "insert into receipts values(?,?,?,?)", (now, code, len(batch), batch[0][0])
        )
        c.execute(
            "delete from receipts where rowid not in (select rowid from receipts order by rowid desc limit 200)"
        )


def search(m, now):
    from joserfc import jwt
    from joserfc.jwk import RSAKey

    file = Path(os.getenv("TISA_GSC", "/etc/tisa-gsc/search-console.json"))
    if not file.is_file() or not os.getenv("BASE_URL"):
        return
    with m.conn() as c:
        if int(pref(c, "next") or 0) > now:
            return
        save(c, "next", str(now + 3600))
        urls = [m.site + m.path(k) for k in public(m.docs(c))]
        checked = dict(c.execute("select url,at from inspected"))
    service = json.loads(file.read_text())
    oauth = "https://oauth2.googleapis.com/token"
    assertion = jwt.encode(
        {"alg": "RS256"},
        {
            "iss": service["client_email"],
            "scope": "https://www.googleapis.com/auth/webmasters.readonly",
            "aud": oauth,
            "iat": now,
            "exp": now + 900,
        },
        RSAKey.import_key(service["private_key"]),
    )
    r = requests.post(
        oauth,
        data={
            "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
            "assertion": assertion,
        },
        allow_redirects=False,
        timeout=12,
    )
    r.raise_for_status()
    headers = {"Authorization": "Bearer " + r.json()["access_token"]}
    prop = "sc-domain:" + urlsplit(m.site).hostname
    base = "https://www.googleapis.com/webmasters/v3/sites/" + quote(prop, safe="")
    end = dt.datetime.now(ZoneInfo("America/Los_Angeles")).date() - dt.timedelta(days=3)

    def call(url, body=None):
        r = requests.request(
            "POST" if body else "GET",
            url,
            headers=headers,
            json=body,
            timeout=14,
            allow_redirects=False,
        )
        r.raise_for_status()
        return r.json()

    report = {"at": now, "end": str(end)}
    for dim in ("", "query", "page"):
        result = call(
            base + "/searchAnalytics/query",
            dict(
                startDate=str(end - dt.timedelta(days=27)),
                endDate=str(end),
                dimensions=[dim] if dim else [],
                rowLimit=100,
            ),
        ).get("rows", [])
        report[dim or "all"] = [
            v for v in result if dim != "page" or v["keys"][0] in urls
        ][:20]
    report["maps"] = [
        s
        for s in call(base + "/sitemaps").get("sitemap", [])
        if s["path"] == m.site + "/sitemap.xml"
    ]
    with m.conn() as c:
        save(c, "report", json.dumps(report))
        save(c, "error", "")
    for url in sorted(urls, key=lambda u: checked.get(u, 0))[:8]:
        if checked.get(url, 0) > now - 86400:
            continue
        row = call(
            "https://searchconsole.googleapis.com/v1/urlInspection/index:inspect",
            dict(inspectionUrl=url, siteUrl=prop),
        )["inspectionResult"].get("indexStatusResult", {})
        with m.conn() as c:
            c.execute(
                "insert or replace into inspected values(?,?,?)",
                (
                    url,
                    now,
                    row.get("verdict", "—") + " · " + row.get("coverageState", "—"),
                ),
            )
        time.sleep(0.35)
    with m.conn() as c:
        save(c, "next", str(now + 3600))


def loop():
    import studio as m

    while True:
        for fn in (sync, search):
            try:
                fn(m, m.utc())
            except Exception as e:
                logging.warning("SEO %s: %s", fn.__name__, type(e).__name__)
                if fn is search:
                    try:
                        with m.conn() as c:
                            save(
                                c,
                                "error",
                                type(e).__name__
                                + " "
                                + str(
                                    getattr(
                                        getattr(e, "response", None), "status_code", ""
                                    )
                                ),
                            )
                    except Exception:
                        pass
        time.sleep(90)
