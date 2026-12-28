from core import *
import requests, logging, sys

log = logging.getLogger("tisa")
buttons = [
    ["دریافتی", "پرداختی"],
    ["نزدیک سررسید", "سررسید گذشته"],
    ["جستجو", "جستجوی صیادی"],
    ["گزارش", "فاکتور PDF"],
    ["قطع اتصال"],
]
keyboard = {"keyboard": buttons, "resize_keyboard": True, "is_persistent": True}


def api(method, files=None, **data):
    r = requests.post(
        "https://api.telegram.org/bot" + os.environ["BOT_TOKEN"] + "/" + method,
        data=data,
        files=files,
        timeout=35,
    )
    if not r.ok:
        raise RuntimeError("Telegram HTTP " + str(r.status_code))
    return r.json()["result"]


def tell(chat, text, menu=keyboard):
    return api(
        "sendMessage",
        chat_id=chat,
        text=text,
        reply_markup=json.dumps(menu, ensure_ascii=False),
    )


def document(chat, name, b):
    return api("sendDocument", chat_id=chat, files={"document": (name, b)})


def line(r):
    return f"{r['kind']} | {r['person']} | {fa(r['num'])}\n{money(r['amount'])} ریال • {fa(r['due'])} • {r['status']}"


def handle(update):
    cb = update.get("callback_query")
    m = cb["message"] if cb else update.get("message", {})
    ch = m.get("chat", {})
    chat = ch.get("id")
    if ch.get("type") != "private" or chat != (cb or m).get("from", {}).get("id"):
        return
    if cb:
        api("answerCallbackQuery", callback_query_id=cb["id"])
    t = m.get("text", "").strip()
    action = cb["data"] if cb else ""
    with db() as c:
        c.execute("begin immediate")
        u = one(c, "select * from users where chat=?", chat)
        if not u and t.startswith("/start "):
            c.execute(
                "update users set chat=?,pair=null where pair=? and expiry>? and chat is null",
                (chat, digest(t[7:].strip().encode()), int(time.time())),
            )
            u = one(c, "select * from users where chat=?", chat)
        if u and not cb:
            c.execute(
                "update users set mode=? where chat=?",
                (t if t in buttons[2] else None, chat),
            )
    if not u:
        return tell(
            chat,
            "دستور اتصال را از تنظیمات چک‌یار تیسا بگیرید.",
            {"remove_keyboard": True},
        )
    uid = u["id"]
    mode = u["mode"]
    f = {}
    if cb:
        op, _, cid = action.partition(":")
        r = get(uid, cid)
        if not r:
            return tell(chat, "چک پیدا نشد.")
        if op == "pdf":
            return document(chat, "Tisa.pdf", pdf([r]))
        if op == "pic":
            with db(uid) as c:
                b = one(c, "select preview from pics where hash=?", r["pic"])
            return (
                document(chat, "check.webp", b[0])
                if b
                else tell(chat, "تصویری وجود ندارد.")
            )
        return tell(
            chat,
            line(r)
            + f"\nصیادی: {fa(r['sayad'])}\nصدور: {fa(r['issued'])} • {r['medium']} • {r['owner']}\nموبایل: {fa(r['phone'])}\nپروژه: {r['project']}\nواگذاری: {r['recipient']}\n{r['note']}",
            {
                "inline_keyboard": [
                    [{"text": "فاکتور PDF", "callback_data": "pdf:" + cid}]
                    + (
                        [{"text": "تصویر", "callback_data": "pic:" + cid}]
                        if r["pic"]
                        else []
                    )
                ]
            },
        )
    if t == "قطع اتصال":
        with db() as c:
            c.execute("update users set chat=null,pair=null where id=?", (uid,))
        return tell(chat, "اتصال قطع شد.", {"remove_keyboard": True})
    if t.startswith("/start"):
        return tell(chat, "به چک‌یار تیسا خوش آمدید. یک گزینه انتخاب کنید.")
    if t in buttons[2]:
        return tell(
            chat,
            "شناسه ۱۶ رقمی را بفرستید."
            if t == buttons[2][1]
            else "شماره چک، نام، موبایل یا پروژه را وارد کنید.",
        )
    if t in kinds:
        f = {"kind": t}
    elif t in buttons[1]:
        f = {"time": "near" if t == buttons[1][0] else "late"}
    elif t not in buttons[3]:
        if not mode or not t:
            return tell(chat, "از منو انتخاب کنید.")
        f = {"q" if mode == "جستجو" else "sayad": t}
    rs = rows(uid, f)
    if not rs:
        return tell(chat, "چکی پیدا نشد.")
    if t == "فاکتور PDF":
        return document(chat, "Tisa.pdf", pdf(rs))
    if t == "گزارش":
        return tell(
            chat,
            "گزارش چک‌ها • "
            + fa(today())
            + "\n"
            + "\n".join(
                f"{k}: {fa(len(a))} چک، {money(sum(x['amount'] for x in a))} ریال"
                for k in kinds + statuses
                for a in [[x for x in rs if k in (x["kind"], x["status"])]]
            ),
        )
    for i in range(0, len(rs), 8):
        if user(uid)["chat"] != chat:
            return
        chunk = rs[i : i + 8]
        tell(
            chat,
            "\n\n".join(line(x) for x in chunk),
            {
                "inline_keyboard": [
                    [
                        {
                            "text": "مشاهده چک " + fa(x["num"]),
                            "callback_data": "show:" + x["id"],
                        }
                    ]
                    for x in chunk
                ]
            },
        )
        time.sleep(1.1)


def poll():
    with db() as c:
        offset = one(c, "select val from offsets where id=1")
    for upd in api(
        "getUpdates",
        offset=offset[0] if offset else 0,
        timeout=20,
        allowed_updates='["message","callback_query"]',
    ):
        try:
            handle(upd)
        except Exception as e:
            log.error("update failed: %s", type(e).__name__)
        with db() as c:
            c.execute(
                "insert or replace into offsets values(1,?)", (upd["update_id"] + 1,)
            )


def tick(task):
    with db() as c:
        users = c.execute("select * from users").fetchall()
    for u in users:
        uid = u["id"]
        try:
            if task == "backup":
                interval = schedules[u["schedule"]]
                ts = int(time.time())
                if interval and ts - u["last"] >= interval:
                    backup(uid)
                    with db() as c:
                        c.execute("update users set last=? where id=?", (ts, uid))
            elif u["alerts"] and u["chat"] and env("BOT_TOKEN") and now().hour >= 8:
                for r in rows(uid, {"time": "near"}):
                    d = days(r["due"])
                    key = (r["id"], r["due"], d)
                    if str(d) not in r["alerts"].split(","):
                        continue
                    with db(uid) as c:
                        if one(
                            c,
                            "select 1 from sent where cid=? and due=? and period=?",
                            *key,
                        ):
                            continue
                        live = user(uid)
                        if live["chat"] != u["chat"] or not live["alerts"]:
                            break
                        fresh = get(uid, r["id"])
                        if not fresh or fresh["rev"] != r["rev"]:
                            continue
                        tell(
                            u["chat"],
                            ("سررسید امروز" if not d else fa(d) + " روز تا سررسید")
                            + "\n"
                            + line(r),
                        )
                        c.execute("insert or ignore into sent values(?,?,?)", key)
                    time.sleep(1.1)
        except Exception as e:
            log.error("%s failed for %s: %s", task, uid, type(e).__name__)


if __name__ == "__main__":
    task = sys.argv[1]
    while True:
        try:
            if task == "bot":
                poll()
            else:
                tick(task)
                time.sleep(30)
        except Exception as e:
            log.error("%s: %s", task, type(e).__name__)
            time.sleep(10)
