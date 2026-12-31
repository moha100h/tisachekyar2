"""Mount the financial views under /demo with a separate session and temporary ledgers."""

import fcntl, shutil, time, re, secrets, os
from contextlib import contextmanager
from flask import request, g, session, abort, redirect
from flask.sessions import SecureCookieSessionInterface
import core as c

ROOT = c.home / "showcase"
TTL = 1800
READ = set(
    "index edit quick remove detail image bill help_center settings security trash notifications excel batch branding brand_logo swap exchanges delay_alert renew".split()
)
WRITE = set(
    "alive edit quick delete bill tour_done settings trash mark filters batch branding swap follow_settings delay_alert renew logout".split()
)


def active():
    return request.environ.get("tisa.showcase", False)


class Cookies(SecureCookieSessionInterface):
    def get_cookie_name(self, app):
        return "tisa_trial" if active() else super().get_cookie_name(app)

    def get_cookie_path(self, app):
        return "/demo" if active() else super().get_cookie_path(app)

    def get_signing_serializer(self, app):
        if not active():
            return super().get_signing_serializer(app)
        from itsdangerous import URLSafeTimedSerializer

        return URLSafeTimedSerializer(
            app.secret_key,
            salt="tisa-showcase-v1",
            serializer=self.serializer,
            signer_kwargs={
                "key_derivation": self.key_derivation,
                "digest_method": self.digest_method,
            },
        )


@contextmanager
def guard():
    ROOT.mkdir(mode=0o700, exist_ok=True)
    with (ROOT / "lock").open("a") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        yield


def purge():
    with guard():
        for p in ROOT.iterdir():
            if (
                re.fullmatch("[a-f0-9]{32}", p.name)
                and (p / "created" if (p / "created").exists() else p).stat().st_mtime
                < time.time() - TTL - 300
            ):
                shutil.rmtree(p, ignore_errors=True)


def seed(uid):
    with c.db() as d:
        d.execute(
            "insert into users(id,email,name,schedule,alerts) values(?,?,?,?,0)",
            (uid, "demo@example.invalid", "کاربر آزمایشی", "خاموش"),
        )
    with c.db(uid) as ledger:
        ledger.execute("begin immediate")
        seed_rows(uid,ledger)

def seed_rows(uid,ledger):
    for i, (name, project, value, days, status) in enumerate(
        [
            ("شرکت بهین", "ساختمان صبا", 387500000, -8, 1),
            ("مریم رضایی", "تجهیزات", 335000000, 1, 0),
            ("سامان راد", "ساختمان صبا", 385000000, -2, 2),
            ("شرکت نگین", "تجهیزات", 480000000, 0, 0),
            ("مهتاب پارسا", "بازسازی دفتر", 253000000, 3, 0),
            ("رضا شفیعی", "ساختمان صبا", 174000000, 7, 0),
            ("نوید آریا", "تجهیزات", 636000000, 9, 1),
            ("مریم رضایی", "تجهیزات", 82000000, -4, 0),
            ("شرکت بهین", "بازسازی دفتر", 79000000, 12, 4),
            ("نوید آریا", "ساختمان صبا", 310000000, 2, 0),
        ]
    ):
        c.save(
            uid,
            dict(
                kind=c.kinds[i % 2],
                owner="مشتری" if i % 2 == 0 else "خودم",
                medium="دیجیتال" if i == 2 else "کاغذی",
                num=str(352701 + i),
                sayad=str(1085324586002130 + i),
                status=c.statuses[status],
                recipient="گروه آفتاب" if status == 4 else "",
                amount=str(value),
                person=name,
                project=project,
                issued=c.jal(c.now() - c.jd.timedelta(days=45)),
                due=c.jal(c.now() + c.jd.timedelta(days=days)),
                a7=1,
                a3=1,
                a1=1,
                a0=1,
            ),
            conn=ledger,
            image=(c.root / "static/sample-card.webp").read_bytes() if i == 9 else None,
        )


def enter(rate):
    g.trial = True
    g.u = None
    op = request.endpoint
    post = request.method == "POST"
    if request.routing_exception is not None:return None
    if (
        op not in (WRITE if post else READ)
        or request.method not in ("GET", "HEAD", "POST")
    ):
        abort(403)
    uid = session.get("guest", "")
    fresh = not (
        re.fullmatch("[a-f0-9]{32}", uid)
        and session.get("until", 0) > time.time()
        and (ROOT / uid / "accounts.db").is_file()
    )
    if fresh:
        if request.headers.get("X-Tisa"):
            return {
                "error": "زمان دمو تمام شد. برای شروع دوباره صفحه را تازه کنید."
            }, 409
        if (
            post
            or (op != "edit" or request.path != "/check/new")
            and op
            not in (
                "index",
                "notifications",
                "settings",
                "help_center",
                "security",
                "exchanges",
                "branding",
                "batch",
                "trash",
            )
        ):
            return (
                redirect("/demo")
                if not post
                else ("جلسه دمو پایان یافت؛ دمو را دوباره باز کنید.", 409)
            )
        rate(
            "showcase:" + str(request.headers.get("X-Real-IP", request.remote_addr)),
            18,
            900,
        )
        uid = c.ident()
        with guard():
            if sum(1 for p in ROOT.iterdir() if p.is_dir()) >= 300:
                abort(503)
            (ROOT / uid).mkdir(mode=0o700)
            (ROOT / uid / "created").touch()
        session.clear()
        session.update(
            guest=uid, until=int(time.time()) + TTL, csrf=secrets.token_urlsafe(30)
        )
    g.trial_token = c.trial_dir.set(ROOT / uid)
    if fresh:
        seed(uid)
        if request.headers.get("DNT") != "1":
            import studio

            studio.stat("/demo");studio.track("demo")
    g.u = dict(c.user(uid), idle_minutes=0)
    if post:
        request.max_content_length = 256 * 1024
        if not secrets.compare_digest(
            session["csrf"].encode(), request.form.get("csrf", "").encode()
        ):
            abort(400)
        if op == "logout":
            session.clear()
            with guard():
                shutil.rmtree(ROOT / uid, ignore_errors=True)
            return redirect("/")
        rate("trial-write", 65, 300)
        if any(item.filename for _, item in request.files.items(multi=True)):
            raise ValueError("بارگذاری فایل واقعی در دمو غیرفعال است.")
        if op in ("edit", "batch", "swap") and not (
            op == "edit" and request.view_args.get("cid")
        ):
            with c.db(uid) as d:
                if d.execute("select count(*) from checks").fetchone()[0] >= 50:
                    raise ValueError("ظرفیت دفتر آزمایشی تکمیل است.")
    if op in ("bill", "excel") or (op == "exchanges" and "pdf" in request.args):
        rate("trial-print", 5, 300)


def mount(app):
    original = app.wsgi_app

    def dispatch(env, start):
        path = env["PATH_INFO"]
        if path == "/demo" or path.startswith("/demo/"):
            env["tisa.showcase"] = True
            env["PATH_INFO"] = path[5:] or "/"
        return original(env, start)

    app.wsgi_app = dispatch
    app.session_interface = Cookies()

    @app.teardown_request
    def clear(error):
        token = g.pop("trial_token", None)
        if token is not None:
            c.trial_dir.reset(token)

    @app.after_request
    def scope(r):
        if not active() or r.status_code>=400:
            return r
        if (
            r.location
            and r.location.startswith("/")
            and request.endpoint != "logout"
            and r.location != "/demo"
        ):
            r.location = "/demo" + r.location
        if r.mimetype == "text/html" and not r.direct_passthrough:
            text = r.get_data(as_text=True)
            text = re.sub(
                r'(<[^<>]*?\s(?:href|action|src)=")/(?!static/|/)', r"\1/demo/", text
            )
            text = text.replace('href="/demo/signup"', 'href="/signup"').replace(
                'href="/demo/site-exit"', 'href="/"'
            )
            r.set_data(text)
        return r
