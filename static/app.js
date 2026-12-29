const $ = (s, root = document) => root.querySelector(s),
  $$ = (s, root = document) => Array.from(root.querySelectorAll(s)),
  popup = $("#popup"),
  toast = $("#toast"),
  zoom = $("#zoom");
const digits = (s) =>
  s.replace(/[۰-۹٠-٩]/g, (ch) => String(ch.charCodeAt(0) % 16));
const clean = (s) => digits(s).replace(/[٬, ]/g, "");
const options = { headers: { "X-Tisa": "1" }, cache: "no-store" };
let busy = false,
  dirty = false,
  loading = false,
  noticeTimer,
  previewURL,
  controller,
  delay,
  returnTo,
  serial = 0;
function message(s) {
  clearTimeout(noticeTimer);
  toast.textContent = s;
  toast.hidden = false;
  noticeTimer = setTimeout(() => (toast.hidden = true), 4600);
}
function error(s) {
  const out = $(".error", popup.open ? popup : document);
  if (!out) return message(s);
  out.textContent = s;
  out.hidden = false;
  if (popup.open) popup.scrollTop = 0;
  else out.scrollIntoView({ block: "center" });
}
async function checked(url, opts = {}) {
  const res = await fetch(url, { ...options, ...opts });
  if (new URL(res.url).pathname === "/login") {
    location.assign("/login");
    throw Error("دوباره وارد شوید.");
  }
  if (!res.ok) {
    let text = {
      409: "اطلاعات تغییر کرده است؛ پنجره را ببندید و دوباره باز کنید.",
      404: "چک پیدا نشد.",
      413: "حجم فایل بیش از حد مجاز است.",
      400: "فرم منقضی شده است. دوباره وارد شوید.",
    }[res.status];
    if (res.headers.get("content-type")?.includes("json"))
      text = (await res.json()).error;
    throw Error(text || "درخواست انجام نشد. دوباره تلاش کنید.");
  }
  return res;
}
function explain(e) {
  return e instanceof TypeError
    ? "ارتباط با سرور برقرار نشد. اتصال را بررسی کنید."
    : e.message;
}
async function page(url, opts) {
  let res = await checked(url, {...opts,headers:{...options.headers,"X-Tisa-Fragment":"1"}});
  return new DOMParser().parseFromString(await res.text(), "text/html");
}
function cancel() {
  if (busy || loading || (dirty && !confirm("تغییرات ذخیره نشده‌اند. پنجره بسته شود؟")))
    return;
  dirty = false;
  if (returnTo) {
    const back = returnTo;
    returnTo = null;
    openSheet(back);
  } else popup.close();
}
popup.oncancel = (e) => {
  e.preventDefault();
  cancel();
};
popup.onclose = () => {
  if (popup.open) return;
  popup.replaceChildren();
  if (previewURL) URL.revokeObjectURL(previewURL);
  returnTo = null;
};
function toggle(f) {
  let input = f.elements.recipient;
  if (!input) return;
  const active = f.elements.status.value === "واگذارشده";
  input.required = active;
  input.disabled = !active;
  input.parentNode.hidden = !active;
}
function format(a) {
  const n = clean(a.value);
  if (!/^\d+$/.test(n)) return;
  const old = clean(a.value.slice(0, a.selectionStart)).length;
  a.value = n.replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  let j = 0;
  for (let i = 0; i < old && j < a.value.length; j++)
    if (a.value[j] !== ",") i++;
  a.setSelectionRange(j, j);
}
function setup(root) {
  let f = $("[data-save]", root);
  if (!f) return;
  toggle(f);
  if (f.elements.amount) format(f.elements.amount);
}
setup(document);
async function openSheet(url) {
  if (loading || busy) return;
  loading = true;
  document.body.classList.add("loading");
  try {
    const doc = await page(url),
      sheet = $(".sheet", doc);
    if (!sheet) throw Error("فرم در دسترس نیست.");
    if (url.startsWith("/check/new")) returnTo = null;
    else if (popup.open && $(".bill", popup))
      returnTo = url.split("/").slice(0, 3).join("/");
    popup.replaceChildren(sheet);
    dirty = false;
    setup(popup);
    if (!popup.open) popup.showModal();
    popup.scrollTop = 0;
  } catch (e) {
    error(explain(e));
  } finally {
    loading = false;
    document.body.classList.remove("loading");
  }
}
const drawer = $('#drawer'), burger = $('.burger');
const compactNav = matchMedia('(max-width:1180px)');
function side(open) {
  if (!drawer) return;
  open = open && compactNav.matches;
  const wasOpen = document.body.classList.contains('shown');
  document.body.classList.toggle('shown', open);
  burger.setAttribute('aria-expanded', String(open));
  drawer.inert = compactNav.matches && !open;
  for (const el of $$('body > header, body > main, body > .dock')) el.inert = open;
  if (open) {
    drawer.scrollTop = 0;
    $('#drawerClose').focus({preventScroll:true});
  } else if (wasOpen) {
    (compactNav.matches ? burger : $('.brand',drawer)).focus({preventScroll:true});
  }
}
if (drawer) {
  side(false);
  compactNav.addEventListener('change', () => {
    drawer.classList.remove('animated');
    side(false);
  });
  window.addEventListener('pageshow', e => { if (e.persisted) side(false); });
  drawer.addEventListener('keydown', e => {
    if (e.key !== 'Tab' || !document.body.classList.contains('shown')) return;
    const links = $$('a, button',drawer);
    const first = links[0], last = links.at(-1);
    if (e.shiftKey ? e.target===first : e.target===last) {
      e.preventDefault();
      (e.shiftKey ? last : first).focus();
    }
  });
}
document.addEventListener("click", (e) => {
  const a = e.target.closest("a");
  if (a && a.hasAttribute("data-popup") && !e.ctrlKey && !e.metaKey) {
    e.preventDefault();
    openSheet(a.getAttribute("href"));
  } else if (a?.hasAttribute("data-close") && popup.open) {
    e.preventDefault();
    cancel();
  } else if (e.target.closest(".burger")) { drawer.classList.add("animated"); side(true); }
  else if (e.target.id === "shade" || e.target.closest("#drawerClose")) side(false);
  else if (e.target.closest("[data-zoom]")) {
    $("img", zoom).src = $("[data-zoom] img").src;
    zoom.showModal();
  } else if (e.target.closest("#zoom button")) zoom.close();
  else if (e.target.closest("#zoom img")) zoom.classList.toggle("large");
  else if (e.target.closest("#expand"))
    $("#advanced").hidden = !$("#advanced").hidden;
});
zoom.onclose = () => zoom.classList.remove("large");
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && document.body.classList.contains("shown"))
    side(false);
});
function filter() {
  clearTimeout(delay);
  controller?.abort();
  const params = new URLSearchParams(new FormData($("#filters")));
  for (let [k, v] of [...params]) if (!v.trim()) params.delete(k);
  refresh("/?" + params, true);
}
async function refresh(url = location.href, partial = false) {
  const id = ++serial;
  controller?.abort();
  controller = new AbortController();
  const selector = partial ? "#results" : "main";
  const area = $(selector);
  area.setAttribute("aria-busy", "true");
  try {
    const doc = await page(url, { signal: controller.signal });
    if (id !== serial || !area.isConnected) return false;
    const updated = $(selector, doc);
    if (!updated) throw Error("داده‌ها دریافت نشدند.");
    area.replaceWith(updated);
    if (partial) history.replaceState(null, "", url);
    return true;
  } catch (e) {
    if (id === serial && e.name !== "AbortError") {
      if (partial) {
        area.inert=false;
        const note=document.createElement('p'); note.className='notice';
        note.textContent=explain(e); area.replaceChildren(note);
        return false;
      }
      message(explain(e));
    }
    return false;
  } finally {
    if(id === serial) area.removeAttribute("aria-busy");
  }
}
document.addEventListener("input", (e) => {
  let el = e.target;
  if (el.closest("[data-save]")) dirty = true;
  if (el.name === "amount") format(el);
  if (el.id === "lookup") {
    let count = 0;
    for (let row of $$(".directory")) {
      row.hidden = !digits(row.dataset.name.toLowerCase()).includes(
        digits(el.value.trim().toLowerCase()),
      );
      if (!row.hidden) count++;
    }
    $("#none").hidden = count > 0;
  }
  if (el.closest("#filters") && el.tagName === "INPUT") {
    ++serial;
    controller?.abort();
    clearTimeout(delay);
    const results = $('#results');
    results.setAttribute('aria-busy','true');
    results.inert=true;
    if (el.isComposing) return;
    delay = setTimeout(filter, ['start','end'].includes(el.name)?550:260);
  }
});
document.addEventListener("change", (e) => {
  let el = e.target;
  if (el.closest("[data-save]") && el.name === "status") toggle(el.form);
  if (el.closest("#filters") && el.tagName === "SELECT") filter();
  if (el.type === "file") {
    const file = el.files[0];
    el.nextElementSibling.textContent = file?.name || "فایلی انتخاب نشده";
    if (el.name === "image" && file) {
      if (previewURL) URL.revokeObjectURL(previewURL);
      previewURL = URL.createObjectURL(file);
      $("#preview").src = previewURL;
      $("#preview").hidden = false;
    }
  }
});
function validate(f) {
  const data = new FormData(f);
  if (
    data.has("amount") &&
    !/^(?!0+$)\d{1,18}$/.test(clean(data.get("amount")))
  )
    throw Error("مبلغ مثبت و حداکثر ۱۸ رقمی وارد کنید.");
  if (data.get("sayad") && !/^\d{16}$/.test(digits(data.get("sayad"))))
    throw Error("شناسه صیادی باید ۱۶ رقمی باشد.");
  if (data.get("phone") && !/^(09|\+989)\d{9}$/.test(digits(data.get("phone"))))
    throw Error("شماره موبایل معتبر نیست.");
  if (data.get("image")?.size > 12 * 1024 ** 2)
    throw Error("حجم عکس بیش از ۱۲ مگابایت است.");
  for (let k of ["issued", "due", "changed"])
    if (data.get(k)) {
      const d = digits(data.get(k)).split(/[\/-]/);
      if (
        d.length !== 3 ||
        !d.every((x) => /^\d+$/.test(x)) ||
        d[0].length !== 4 ||
        d[1] < 1 ||
        d[1] > 12 ||
        d[2] < 1 ||
        d[2] > (d[1] <= 6 ? 31 : 30)
      )
        throw Error("تاریخ شمسی را مانند ۱۴۰۵/۰۱/۰۱ بنویسید.");
      data.set(k, d.map((x) => x.padStart(2, "0")).join("/"));
    }
  if (data.get("issued") > data.get("due"))
    throw Error("سررسید نباید پیش از صدور باشد.");
  return data;
}
document.addEventListener("submit", async (e) => {
  const f = e.target;
  if (f.id === "filters") {
    e.preventDefault();
    filter();
    return;
  }
  if (
    (f.dataset.confirm && !confirm(f.dataset.confirm)) ||
    (f.action.endsWith("/unlink") && !confirm("اتصال تلگرام قطع شود؟"))
  ) {
    e.preventDefault();
    return;
  }
  const op = f.dataset.save;
  const backup = f.action.endsWith("/backup");
  if (!op && !backup) {
    if (busy) e.preventDefault();
    else {
      busy = true;
      const b = $("button", f);
      if (b) b.disabled = true;
    }
    return;
  }
  e.preventDefault();
  if (busy) return;
  busy = true;
  const b = $("button", f),
    text = b.textContent;
  b.disabled = true;
  b.textContent = "در حال پردازش…";
  clearTimeout(delay);
  controller?.abort();
  try {
    const res = await checked(f.action, { method: "POST", body: validate(f) });
    if (backup) {
      const blob = await res.blob();
      if (!blob.type.includes("zip"))
        throw Error("ساخت نسخه پشتیبان انجام نشد.");
      let a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = "Tisa-backup.zip";
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 60000);
      const doc = await page("/settings");
      const container = f.closest("section");
      container.replaceWith(
        $('form[action="/backup"]', doc).closest("section"),
      );
      message("نسخه پشتیبان ساخته شد.");
      return;
    }
    const result = await res.json();
    try {
      localStorage.setItem("ledger-update", Date.now().toString());
    } catch {}
    const msg = {
      new: "چک ثبت شد.",
      edit: "تغییرات ذخیره شد.",
      status: "وضعیت چک تغییر کرد.",
      delete: "چک حذف شد.",
    }[op];
    dirty = false;
    if (!popup.open) {
      location.assign("/?sort=latest");
      return;
    }
    const back = returnTo;
    returnTo = null;
    const newList = op === "new" && !$(".dash");
    const url = newList ? "/?page=ledger&sort=latest" : location.href;
    if (
      newList &&
      (!$("#results") || $("#filters [name=page]").value !== "ledger")
    ) {
      sessionStorage.setItem("feedback", msg);
      location.assign(url);
      return;
    }
    if (newList) history.replaceState(null, "", url);
    if (!back || op === "delete") popup.close();
    const fresh = await refresh(url);
    if (!fresh) {
      location.reload();
      return;
    }
    if (back && op !== "delete") {
      const doc = await page("/check/" + result.id);
      popup.replaceChildren($(".sheet", doc));
      popup.scrollTop = 0;
      const ok = document.createElement("div");
      ok.className = "notice";
      ok.textContent = msg;
      $(".modalhead", popup).after(ok);
    } else message(msg);
  } catch (err) {
    error(explain(err));
  } finally {
    busy = false;
    b.disabled = false;
    b.textContent = text;
  }
});
window.addEventListener("pageshow", (e) => {
  if (e.persisted && !dirty) location.reload();
});
if (sessionStorage.getItem("feedback")) {
  message(sessionStorage.getItem("feedback"));
  sessionStorage.removeItem("feedback");
}

let pending = false;
window.addEventListener("storage", (event) => {
  if (
    event.key !== "ledger-update" ||
    !$("main .dash,main #results,main #lookup")
  )
    return;
  if ($("#filters")) {
    if (!popup.open && !busy) { if(!$("#results").hasAttribute("aria-busy")) refresh(location.href,true); return; }
  }
  if (popup.open || busy) {
    pending = true;
    return;
  }
  refresh();
});
popup.addEventListener("close", () => {
  if (pending && !busy) refresh(location.href,!!$("#filters"));
  pending = false;
});

if ($('#tour')) {
  const tour = $('#tour'), next = $('#forward'), prev = $('#previous'), skip = $('#skip');
  const steps = [
    ['از داشبورد شروع کنید', 'روی «نزدیک سررسید» بزنید تا فقط چک‌های پیش رو را ببینید. هر کارت، فهرست مربوط به خودش را باز می‌کند.'],
    ['چک را با چند لمس ثبت کنید', 'دکمهٔ + را بزنید و نوع چک را انتخاب کنید. مبلغ را به ریال و تاریخ را شمسی بنویسید. عکس چک اختیاری است.'],
    ['وضعیت چک را به‌روز کنید', 'در لیست چک‌ها، نام یا شماره صیادی را جست‌وجو کنید. «تغییر وضعیت» را بزنید؛ سابقهٔ هر تغییر در «مشاهده» می‌ماند.'],
    ['مبلغ‌ها را از دید دیگران پنهان کنید','چشم بالای صفحه عددها را به خط تیره تبدیل می‌کند. برای نمایش دوباره، چشم خط‌خورده را بزنید. عکس، فایل خروجی و ربات تغییری نمی‌کنند.'],
    ['از تلگرام چک ثبت کنید','در تنظیمات، ربات را متصل کنید. در گفت‌وگوی خصوصی «ثبت چک» را بزنید. خلاصه را بررسی کنید؛ تا تأیید شما چکی ثبت نمی‌شود.'],
    ['قبل از سررسید باخبر شوید', 'در تنظیمات، ربات تلگرام را متصل و هشدارها را روشن کنید. زمان یادآوری هر چک را در فرم خودش انتخاب کنید.'],
    ['چند چک را یکجا ثبت کنید','از «ثبت گروهی» ردیف اضافه کنید یا الگوی اکسل را بگیرید. شماره‌ها را متن و مبلغ را ریال بنویسید. با خطای یک ردیف، هیچ چکی ثبت نمی‌شود.'],
    ['دسترسی به حساب را کنترل کنید','برای ورود دومرحله‌ای یا قفل خودکار به «امنیت» بروید. در «زباله‌دان» تا ۳۰ روز فرصت دارید چک حذف‌شده را برگردانید.'],
    ['یک نسخه نزد خودتان نگه دارید', 'در ربات از «حساب و راهنما»، «پشتیبان‌گیری» را بزنید. ارسال خودکار فایل‌های رمزگذاری‌شده را در تنظیمات مدیریت کنید. برای آموزش تصویری، «راهنما» را از منو باز کنید.']
  ];
  let index = 0, saving = false;
  function render(i) {
    index = i;
    $('#stepTitle').textContent = steps[i][0];
    $('#stepText').textContent = steps[i][1];
    $('#stepCount').textContent = `گام ${(i+1).toLocaleString('fa-IR')} از ${steps.length.toLocaleString('fa-IR')}`;
    $('#progress').replaceChildren(...steps.map((_,j)=>{
      const bar = document.createElement('i'); if(j<=i) bar.className='filled'; return bar;
    }));
    $$('#stepArt > div').forEach((el,j)=> el.hidden = i !== j);
    prev.hidden = i===0;
    next.textContent = i===steps.length-1 ? 'پایان آموزش' : 'ادامه';
    $('#tourError').textContent = '';
    tour.scrollTop=0;next.focus({preventScroll:true});
  }
  async function finish() {
    if (saving) return;
    if (!tour.hasAttribute('data-auto')) return tour.close();
    saving = true;
    next.disabled = skip.disabled = prev.disabled = true;
    const stop = new AbortController();
    const timer = setTimeout(()=>stop.abort(),4000);
    try {
      const r = await fetch('/tour/done',{...options,signal:stop.signal,method:'POST',body:new URLSearchParams({csrf:$('input',tour).value})});
      if(!r.ok || !(await r.json()).done) throw Error();
      tour.removeAttribute('data-auto'); tour.close();
    } catch {
      tour.close(); message('پایان آموزش ذخیره نشد. ممکن است در ورود بعدی دوباره نمایش داده شود.');
    } finally { clearTimeout(timer); saving = next.disabled = skip.disabled = prev.disabled = false; }
  }
  $('#guide').onclick = () => { tour.showModal(); render(0); };
  if ($('#replay')) $('#replay').onclick = () => $('#guide').click();
  prev.onclick = () => render(index-1);
  next.onclick = () => index===steps.length-1 ? finish() : render(index+1);
  skip.onclick = finish;
  tour.oncancel = e => { e.preventDefault(); finish(); };
  if(tour.hasAttribute('data-auto')) $('#guide').click();
}
