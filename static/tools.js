(() => {
  "use strict";
  const $ = (id) => document.getElementById(id + "320"),
    mode = $("calc").dataset.id,
    form = $("sheet"),
    fields = $("fields"),
    lines = $("lines"),
    result = $("result");
  const fa = (v) => String(v).replace(/\d/g, (c) => "۰۱۲۳۴۵۶۷۸۹"[c]),
    latin = (v) => v.replace(/[۰-۹٠-٩]/g, (c) => c.charCodeAt(0) % 16),
    money = (n) => n.toLocaleString("fa-IR"),
    split = (s) => s.split(" "),
    has = (s) => split(s).includes(mode),
    months = split(
      "فروردین اردیبهشت خرداد تیر مرداد شهریور مهر آبان آذر دی بهمن اسفند",
    ),
    unit = [
      "",
      "هزار",
      "میلیون",
      "میلیارد",
      "تریلیون",
      "کوادریلیون",
      "کوینتیلیون",
    ];
  const word = (n) => {
    if (!n) return "صفر";
    let chunks = [];
    for (let i = 0; n; i++, n /= 1000n) {
      let g = Number(n % 1000n),
        a = [];
      if (!g) continue;
      if (g >= 100)
        a.push(
          split("صفر یکصد دویست سیصد چهارصد پانصد ششصد هفتصد هشتصد نهصد")[
            Math.floor(g / 100)
          ],
        );
      g %= 100;
      if (g >= 20) {
        a.push(
          split("صفر ده بیست سی چهل پنجاه شصت هفتاد هشتاد نود")[
            Math.floor(g / 10)
          ],
        );
        g %= 10;
      }
      if (g)
        a.push(
          split(
            "صفر یک دو سه چهار پنج شش هفت هشت نه ده یازده دوازده سیزده چهارده پانزده شانزده هفده هجده نوزده",
          )[g],
        );
      chunks.unshift((a.join(" و ") + " " + unit[i]).trim());
    }
    return chunks.join(" و ");
  };
  const today = () => Math.floor((Date.now() + 12600000) / 86400000),
    check = (ok, msg) => {
      if (!ok) throw Error(msg);
    },
    start = (y) => starts[y - 1200],
    offset = (m) => (m <= 7 ? (m - 1) * 31 : 186 + (m - 7) * 30),
    days = (y, m) =>
      m <= 6 ? 31 : m < 12 ? 30 : start(y + 1) - start(y) - 336;
  function parts(n) {
    let y = starts.findIndex((x) => x > n) + 1199;
    check(y >= 1200 && y <= 1600, "تاریخ خارج از محدوده است.");
    let d = n - start(y),
      m = d < 186 ? 1 + Math.floor(d / 31) : 7 + Math.floor((d - 186) / 30);
    return [y, m, d - offset(m) + 1];
  }
  const fmt = (n) =>
      fa(
        parts(n)
          .map((x) => String(x).padStart(2, "0"))
          .join("/"),
      ),
    plus = (n, a) => {
      let [y, m, d] = parts(n);
      y += Math.floor((m - 1 + a) / 12);
      m = ((m - 1 + a) % 12) + 1;
      check(y <= 1600, "موعد نهایی پس از ۱۶۰۰ است.");
      return start(y) + offset(m) + Math.min(d, days(y, m)) - 1;
    };
  function date(v) {
    let a = latin(v.trim()).match(/^(\d{4})[/-](\d{1,2})[/-](\d{1,2})$/),
      [y, m, d] = a ? a.slice(1).map(Number) : [];
    check(
      y >= 1200 && y <= 1600 && m >= 1 && m <= 12 && d >= 1 && d <= days(y, m),
      "تاریخ معتبر شمسی بنویسید؛ مثلاً ۱۴۰۵/۰۷/۱۵",
    );
    return start(y) + offset(m) + d - 1;
  }
  function number(v) {
    let s = latin(v.trim());
    check(
      /^(?:\d+|\d{1,3}(?:[,٬]\d{3})+)$/.test(s),
      "مبلغ را به عدد صحیح با جداکننده درست وارد کنید.",
    );
    let n = BigInt(s.replace(/[,٬]/g, ""));
    check(n > 0n && n < 10n ** 18n, "مبلغ باید مثبت و حداکثر ۱۸ رقمی باشد.");
    return n;
  }
  const val = (k, root = form) =>
      root.querySelector('[data-k="' + k + '"]').value.trim(),
    field = (k, t, kind = "text", v = "") =>
      `<label>${t}<input data-k="${k}" dir="${kind === "text" ? "auto" : "ltr"}" inputmode="${kind === "num" ? "numeric" : "text"}" placeholder="${kind === "date" ? "۱۴۰۵/۰۷/۱۵" : ""}" value="${v}" maxlength="${kind === "text" ? 90 : 28}" required></label>`;
  const amount = () => field("amount", "مبلغ (ریال)", "num"),
    base = (t) => field("base", t, "date", fmt(today())),
    due = () => field("due", "تاریخ سررسید", "date"),
    doc = has("receipt minutes"),
    multi = has("ras weighted sum minutes calendar");
  function clear() {
    $("warning").textContent = "";
    result.replaceChildren();
    $("controls").hidden = true;
    $("note").textContent = "";
  }
  function add() {
    if (lines.children.length >= 100) {
      $("warning").textContent = "حداکثر ۱۰۰ ردیف مجاز است.";
      return;
    }
    let row = document.createElement("div");
    row.className = "line320";
    row.innerHTML =
      (doc ? field("serial", "بانک و شماره چک") : "") +
      amount() +
      (mode === "sum" ? "" : due()) +
      (multi ? '<button type="button" aria-label="حذف ردیف">×</button>' : "");
    lines.append(row);
    if (multi)
      row.lastChild.onclick = () => {
        if (lines.children.length > 1) {
          row.remove();
          clear();
        } else $("warning").textContent = "حداقل یک چک لازم است.";
      };
    clear();
  }
  if (has("words convert"))
    fields.innerHTML =
      field("amount", "مبلغ", "num") +
      '<label>واحد ورودی<select data-k="unit"><option value="1">ریال</option><option value="10">تومان</option></select></label>';
  if (mode === "due") fields.innerHTML = due();
  if (mode === "gap")
    fields.innerHTML = base("تاریخ شروع") + field("due", "تاریخ پایان", "date");
  if (mode === "months")
    fields.innerHTML =
      base("تاریخ مبنا") + field("count", "تعداد ماه", "num", "۱");
  if (mode === "installments")
    fields.innerHTML =
      amount() +
      base("سررسید اولین قسط") +
      field("count", "تعداد قسط ماهانه", "num", "۱۲");
  if (has("ras weighted")) fields.innerHTML = base("تاریخ مبنا");
  if (doc)
    fields.innerHTML =
      field("from", "تحویل‌دهنده") +
      field("to", "تحویل‌گیرنده") +
      base("تاریخ تحویل");
  if (doc || multi) add();
  if (multi) {
    $("add").hidden = false;
    $("add").onclick = add;
  }
  form.oninput = clear;
  form.onreset = () => {
    lines.replaceChildren();
    if (doc || multi) add();
    clear();
  };
  const put = (s, tag = "p", el = result) => {
    let x = document.createElement(tag);
    x.textContent = s;
    el.append(x);
    return x;
  };
  function table(head, rows) {
    let box = put("", "div");
    box.className = "scroll";
    let t = put("", "table", box);
    for (let [i, r] of [head, ...rows].entries()) {
      let tr = (
        i ? t.tBodies[0] || t.createTBody() : t.createTHead()
      ).insertRow();
      for (let v of r) put(v, i ? "td" : "th", tr);
    }
  }
  function fraction(n, d) {
    let x = ((n < 0n ? -n : n) * 200n + d) / (2n * d);
    return (
      (n < 0n ? "−" : "") +
      fa(x / 100n) +
      (x % 100n ? "٫" + fa(String(x % 100n).padStart(2, "0")) : "")
    );
  }
  function calc() {
    if (has("words convert")) {
      let n = number(val("amount")) * BigInt(val("unit"));
      put(money(n) + " ریال", "h3");
      put(word(n) + " ریال");
      put(fraction(n, 10n) + " تومان", "h3");
      put(
        word(n / 10n) +
          (n % 10n ? " و " + word(n % 10n) + " دهم" : "") +
          " تومان",
      );
      return;
    }
    if (has("due gap")) {
      let a = mode === "due" ? today() : date(val("base")),
        b = date(val("due"));
      put(fmt(a) + " تا " + fmt(b));
      put(
        fa(Math.abs(b - a)) +
          " روز " +
          (b < a
            ? mode === "gap"
              ? "به عقب"
              : "تأخیر"
            : b === a
              ? "· همان روز"
              : mode === "gap"
                ? "به جلو"
                : "تا موعد"),
        "h3",
      );
      if (mode === "gap")
        put("با احتساب هر دو تاریخ: " + fa(Math.abs(b - a) + 1) + " روز");
      return;
    }
    if (has("months installments")) {
      let n = number(val("count")),
        a = date(val("base"));
      check(n <= 360n, "حداکثر ۳۶۰ ماه مجاز است.");
      if (mode === "months") {
        let b = plus(a, Number(n));
        put(fmt(b) + " · " + months[parts(b)[1] - 1], "h3");
        put(fa(b - a) + " روز پس از مبنا");
        return;
      }
      let v = number(val("amount"));
      check(v >= n, "مبلغ کل کمتر از تعداد قسط است.");
      table(
        ["قسط", "موعد", "ریال"],
        Array.from({ length: Number(n) }, (_, i) => [
          fa(i + 1),
          fmt(plus(a, i)),
          money(v / n + (BigInt(i) < v % n ? 1n : 0n)),
        ]),
      );
      put("جمع: " + money(v) + " ریال");
      return;
    }
    let rows = Array.from(lines.children, (r) => ({
        n: number(val("amount", r)),
        d: mode === "sum" ? 0 : date(val("due", r)),
        s: doc ? val("serial", r) : "",
      })),
      total = rows.reduce((a, r) => a + r.n, 0n);
    if (doc) {
      let names = [val("from"), val("to")];
      check(
        names.every(Boolean) && rows.every((r) => r.s),
        "مشخصات تحویل را کامل کنید.",
      );
      check(
        new Set(rows.map((r) => latin(r.s).replace(/\s/g, ""))).size ===
          rows.length,
        "بانک و شماره چک تکراری است.",
      );
      put("تاریخ تحویل: " + fmt(date(val("base"))));
      put("تحویل‌دهنده: " + names[0] + " • تحویل‌گیرنده: " + names[1]);
      put(
        "برگ‌های زیر صرفاً تحویل گرفته شدند. این فرم به معنای وصول وجه یا ثبت انتقال در صیاد نیست.",
      );
      table(
        ["بانک و شماره", "سررسید", "ریال"],
        rows.map((r) => [r.s, fmt(r.d), money(r.n)]),
      );
    }
    put(fa(rows.length) + " برگ · " + money(total) + " ریال", "h3");
    if (doc || mode === "sum") put(word(total) + " ریال");
    if (doc) put("امضای تحویل‌دهنده　　　　　　　　 امضای تحویل‌گیرنده", "h4");
    if (has("ras weighted")) {
      let a = date(val("base")),
        num = rows.reduce((s, r) => s + r.n * BigInt(r.d - a), 0n),
        offset = (2n * num + total) / (2n * total);
      if (2n * num + total < 0n && (2n * num + total) % (2n * total)) offset--;
      put("تاریخ رأس: " + fmt(a + Number(offset)), "h3");
      put("فاصله وزنی تا مبنا: " + fraction(num, total) + " روز");
      put(
        "میانگین ساده: " +
          fraction(
            BigInt(rows.reduce((s, r) => s + r.d - a, 0)),
            BigInt(rows.length),
          ) +
          " روز",
      );
      rows.sort((x, y) => x.d - y.d);
      put("اولین تا آخرین: " + fmt(rows[0].d) + " تا " + fmt(rows.at(-1).d));
      table(
        ["موعد", "ریال", "وزن", "اثر (روز)"],
        rows.map((r) => [
          fmt(r.d),
          money(r.n),
          fraction(100n * r.n, total) + "٪",
          fraction(r.n * BigInt(r.d - a), total),
        ]),
      );
      put(
        "اعداد نمایشی تا دو رقم اعشار؛ تاریخ بر اساس کسر دقیق محاسبه شده است.",
      );
    }
    if (mode === "calendar") {
      let periods = new Map();
      for (let { n, d } of rows.sort((x, y) => x.d - y.d)) {
        let [y, m, j] = parts(d),
          first = d - j + 1;
        if (!periods.has(first)) periods.set(first, new Map());
        let group = periods.get(first);
        let [count, v] = group.get(j) || [0, 0n];
        group.set(j, [count + 1, v + n]);
      }
      for (let [first, group] of periods) {
        let [y, m] = parts(first);
        put(
          months[m - 1] +
            " " +
            fa(y) +
            " · " +
            money([...group.values()].reduce((s, r) => s + r[1], 0n)) +
            " ریال",
          "h3",
        );
        let grid = put("", "div");
        grid.className = "grid320";
        for (let s of split("ش ی د س چ پ ج")) put(s, "b", grid);
        for (let i = 0; i < (first + 5 + 700000) % 7; i++)
          put("", "span", grid);
        for (let i = 1; i <= days(y, m); i++)
          put(fa(i), group.has(i) ? "mark" : "span", grid);
        for (let [j, [count, v]] of group)
          put(
            fa(j) +
              " " +
              months[m - 1] +
              " · " +
              fa(count) +
              " برگ · " +
              money(v) +
              " ریال",
          );
      }
    }
  }
  form.onsubmit = (e) => {
    e.preventDefault();
    clear();
    try {
      calc();
      $("controls").hidden = false;
      if (innerWidth < 800) result.scrollIntoView({ block: "center" });
    } catch (e) {
      clear();
      $("warning").textContent = e.message;
    }
  };
  $("print").onclick = () => window.print();
  async function copy(s) {
    try {
      await navigator.clipboard.writeText(s);
      $("note").textContent = "کپی شد.";
    } catch {
      $("note").textContent = "اجازه کپی ندارید؛ متن را دستی انتخاب کنید.";
    }
  }
  $("copy").onclick = () => copy(result.innerText);
  $("share").onclick = () => {
    const url = location.origin + location.pathname;
    navigator.share ? navigator.share({ url }).catch(() => {}) : copy(url);
  };
})();
