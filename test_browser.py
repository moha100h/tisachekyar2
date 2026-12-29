"""Run on a development host with Chromium, not against production."""

import os, tempfile, subprocess, sys, secrets, time, requests
from pathlib import Path
from contextlib import contextmanager


@contextmanager
def server():
    with tempfile.TemporaryDirectory() as data:
        env = dict(
            os.environ,
            TISA_DATA=data,
            TISA_SECRET=secrets.token_hex(32),
            BASE_URL="",
            GOOGLE_ID="",
            GOOGLE_SECRET="",
            BOT_TOKEN="",
        )
        child = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "gunicorn",
                "-w",
                "2",
                "-b",
                "127.0.0.1:8724",
                "app:app",
            ],
            env=env,
        )
        try:
            for _ in range(50):
                if child.poll() is not None:
                    raise RuntimeError("Test server failed")
                try:
                    if requests.get("http://127.0.0.1:8724/login", timeout=2).ok:
                        break
                except requests.RequestException:
                    time.sleep(0.2)
            yield Path(data)
        finally:
            child.terminate()
            child.wait(timeout=8)


from playwright.sync_api import sync_playwright
import os, sqlite3, uuid
from werkzeug.security import generate_password_hash
from pathlib import Path
import io
from PIL import Image
import zipfile

img = Image.effect_noise((500, 400), 30)
b = io.BytesIO()
img.save(b, "PNG")
pic = b.getvalue()
base = "http://127.0.0.1:8724"
uid = uuid.uuid4().hex
email = uid + "@example.org"
pwd = uuid.uuid4().hex
with server() as testdir, sync_playwright() as pl:
    browser = pl.chromium.launch(args=["--no-sandbox", "--disable-dev-shm-usage"])
    p = browser.new_page(viewport={"width": 1280, "height": 850})
    p.set_default_timeout(16000)
    p.on("pageerror", lambda e: print(e))
    p.goto(base + "/login")
    p.evaluate("document.fonts.ready")
    p.screenshot(path="signin.png")

    def field(n):
        return p.locator("[name=" + n + "]")

    def click(t):
        p.get_by_text(t, exact=True).first.click()

    def fill(n, v):
        field(n).fill(v)

    def login():
        fill("email", email)
        fill("password", pwd)
        click("ورود")
        p.wait_for_url(base + "/")

    fill("email", email)
    fill("password", pwd)
    click("ورود")
    p.wait_for_selector(".notice")
    with sqlite3.connect(testdir / "accounts.db") as db:
        db.execute(
            "insert into users(id,email,pw) values(?,?,?)",
            (uid, email, generate_password_hash(pwd)),
        )
    login()
    errors = []
    p.on("pageerror", lambda e: errors.append(str(e)))
    p.on("dialog", lambda d: d.accept())

    def wait(s):
        p.wait_for_selector(s)

    def press(s):
        p.locator(s).first.click()

    def close():
        press("#popup [data-close]")
        p.locator("#popup").wait_for(state="hidden")

    def done():
        p.locator("#popup").wait_for(state="hidden")
        p.locator("[aria-busy=true]").wait_for(state="detached")

    def shot(n):
        p.screenshot(path=n + str(width) + ".png")

    def nav(n):
        if width < 1181:
            press(".burger")
        target = {2:'/?page=ledger', 3:'/?page=people', 4:'/?page=projects', 5:'/?page=reports', 6:'/settings'}[n]
        press(f'.navlinks a[href="{target}"]')
        p.wait_for_load_state()

    for width in [1280, 390]:
        p.set_viewport_size(dict(width=width, height=850))
        p.goto(base + "/")
        wait(".metrics")
        with sqlite3.connect(testdir / "accounts.db") as db:
            db.execute('insert into onboarding values(?)',(uid,))
        p.reload()
        wait('#tour[open]')
        shot('guide')
        press('#forward'); press('#previous')
        if width == 390:
            press('#skip')
        else:
            for _ in range(9): press('#forward')
        p.locator('#tour').wait_for(state='hidden')
        p.reload(); assert not p.locator('#tour').is_visible()
        press('#guide'); press('#skip')
        print(width, 'PASS tour persistence, manual replay, skip and navigation', flush=True)
        press('.dock .quick' if width==390 else 'header .gold')
        wait("#popup form")
        shot("create")
        fill("num", "۰۰۰۱۲۳۴")
        fill("person", "رضا نوری")
        fill("project", "پروژه فرهنگ")
        fill("amount", "1300000000")
        fill("due", field("issued").input_value())
        fill("sayad", "123")
        press("#popup footer button")
        wait("#popup .error:not([hidden])")
        fill("sayad", str(1234567890000000 + width))
        field("image").set_input_files(
            {"name": "test.png", "mimeType": "image/png", "buffer": pic}
        )
        p.mouse.click(2, 2)
        assert field("num").input_value() == "۰۰۰۱۲۳۴"
        press("#popup footer button")
        done()
        wait("tr[data-id]")
        press(".actions .tool")
        wait("#popup .photo img")
        shot("detail")
        press(".photo")
        wait("#zoom[open]")
        press("#zoom img")
        assert p.locator("#zoom.large").count()
        press("#zoom button")
        with p.expect_download() as d:
            click("دانلود اصل تصویر")
        assert d.value.path().read_bytes() == pic
        press('#popup footer [href$="/status"]')
        wait(".statuses")
        press(".statuses label:nth-child(3)")
        fill("recipient", "سارا")
        fill("reason", "تسویه پروژه")
        shot("status")
        press("#popup footer button")
        wait("#popup .bill .s4")
        assert "تسویه پروژه" in p.locator("#popup").text_content()
        close()
        wait("main .s4")
        press(".ops .edit")
        wait("[name=amount]")
        assert field("person").input_value() == "رضا نوری"
        fill("amount", "1400000000")
        fill("person", "مهتاب پارسا")
        press("#popup footer button")
        done()
        wait('td:has-text("مهتاب پارسا")')
        print(
            width,
            "PASS add, validation, outside click, view, zoom, image download, status history, edit",
            flush=True,
        )
        for card in [
            ".metric:nth-child(1)",
            ".metric:nth-child(2)",
            ".metric:nth-child(3)",
            ".summary a:first-child",
            ".summary a:nth-child(2)",
            ".summary a:last-child",
        ]:
            press(card)
            wait("#results")
            p.goto(base + "/")
        nav(2)
        wait("#filters")
        shot("ledger")
        p.route('**/*q=slow*', lambda route: route.fulfill(status=422,content_type='application/json',body='{"error":"fixture"}'))
        fill('q','slow');wait('#results .notice');fill('q','');wait('tr[data-id]')
        fill('q','111');fill('q','222');fill('q',str(1234567890000000+width));p.wait_for_url('**q='+str(1234567890000000+width));wait('tr[data-id]')
        print(width,'PASS recovery after filter error and rapid typing',flush=True)
        fill("q", "1111111")
        wait(".empty")
        fill("q", str(1234567890000000 + width))
        wait("tr[data-id]")
        field("kind").select_option(label="پرداختی")
        wait(".empty")
        field("kind").select_option(label="دریافتی")
        wait("tr[data-id]")
        field("sort").select_option("high")
        p.wait_for_url("**sort=high*")
        press(".ops .status")
        press(".statuses label:nth-child(2)")
        press("#popup footer button")
        done()
        wait("main .s1")
        press(".ops .remove")
        click("انصراف")
        done()
        assert p.locator("tr[data-id]").count() == 1
        for n in [3, 4]:
            nav(n)
            wait(".directory")
            filllookup = p.locator("#lookup")
            filllookup.fill("غلط")
            wait("#none")
            filllookup.fill("")
            press(".directory .btn")
            wait("tr[data-id]")
        nav(5)
        wait(".report")
        shot("reports")
        with p.context.expect_event(
            "response",
            predicate=lambda response: "/invoice/pdf" in response.url,
            timeout=20000,
        ) as preview:
            with p.expect_popup(timeout=20000) as tab:
                press("#results a[target]")
        assert (
            preview.value.status == 200
            and preview.value.headers["content-type"] == "application/pdf"
        )
        tab.value.close()
        print(width, "PASS print window", flush=True)
        with p.expect_download(timeout=20000) as d:
            press('#results a[download], #results a[href*="download="]')
        assert d.value.path().read_bytes().startswith(b"%PDF")
        print(
            width,
            "PASS six stats links, search, filters, sort, cancel, people, projects, report PDF",
            flush=True,
        )
        nav(6)
        fill("name", "تیسا")
        field("schedule").select_option(label="هفتگی")
        field("alerts").uncheck()
        click("ذخیره تنظیمات")
        wait(".notice")
        assert field("schedule").input_value() == "هفتگی"
        shot("settings")
        with p.expect_download() as d:
            click("ساخت و دانلود پشتیبان")
        archive = d.value.path()
        assert zipfile.is_zipfile(archive)
        nav(2)
        press(".ops .remove")
        press("#popup footer button")
        done()
        wait(".empty")
        nav(6)
        field("file").set_input_files(
            {
                "name": "tisa.zip",
                "mimeType": "application/zip",
                "buffer": archive.read_bytes(),
            }
        )
        fill("proof",pwd)
        field("agree").check()
        click("بررسی و بازیابی")
        wait(".notice")
        nav(2)
        wait("tr[data-id]")
        press(".ops .tool")
        wait("#popup .photo img")
        close()
        press(".ops .remove")
        press("#popup footer button")
        done()
        wait(".empty")
        print(width, "PASS settings, backup, delete, restore", flush=True)
    nav(6)
    fill("current", pwd)
    pwd = uuid.uuid4().hex
    fill("password", pwd)
    fill("confirm", pwd)
    click("تغییر رمز و خروج")
    login()
    press(".burger")
    press(".exit")
    p.wait_for_url(base + "/login")
    assert not errors, errors
    print("PASS password, login, logout, no JS exceptions")
    browser.close()
