const mount312=document.body.dataset.root||'';
const scoped312=u=>mount312&&typeof u==='string'&&u.startsWith('/')&&!u.startsWith('/demo/')?mount312+u:u;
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
  const res = await fetch(scoped312(url), { ...options, ...opts });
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
      {const problem=await res.json();text=problem.error;
      if(problem.review && opts.body instanceof FormData && confirm('پیش از ثبت بررسی کنید:\n'+text+'\n\nبا آگاهی از هشدارها ثبت شود؟')){opts.body.set('ack',problem.review);return checked(url,opts)}}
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
  let res = await checked(url, {...opts,headers:{...options.headers,...opts?.headers,"X-Tisa-Fragment":"1"}});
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
  if(mount312 && url.startsWith('/demo/'))url=url.slice(5);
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
    setup(popup); initParts30();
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
    $("img", zoom).src = $("img",e.target.closest("[data-zoom]")).src;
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
  const savedMode=$('.sel35 [data-mode36]')?.value;
  const id = ++serial;
  controller?.abort();
  controller = new AbortController();
  const selector = partial ? "#results" : "main";
  const area = $(selector);
  area.setAttribute("aria-busy", "true");
  try {
    const doc = await page(url, { signal: controller.signal,headers:partial?{"X-Tisa-Results":"1"}:{} });
    if (id !== serial || !area.isConnected) return false;
    const updated = $(selector, doc);
    if (!updated) throw Error("داده‌ها دریافت نشدند.");
    area.replaceWith(updated);
    const mode=$('.sel35 [data-mode36]');
    if(mode&&savedMode!==undefined)mode.value=savedMode;
    if(mode)document.dispatchEvent(new Event('tisa:results'));
    if (partial) history.replaceState(null, "", scoped312(url));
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
  if ((/^amount[0-9]*$/.test(el.name)||el.dataset.k==="amount") && el.type==="text") format(el);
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
  if (el.type === "file" && !el.closest("#batch")) {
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
  if(f.dataset.save==='swap'){
    let remaining=BigInt($('#balance30',f).dataset.total),size=0;
    for(const n of data.getAll('row')){
      const val=clean(data.get('amount'+n));
      if(!/^\d{1,18}$/.test(val)||BigInt(val)===0n)throw Error('مبلغ هر جایگزین باید عدد صحیح مثبت باشد.');
      remaining-=BigInt(val);const len=data.get('img'+n)?.size||0;size+=len;
      if(len>12*1024**2)throw Error('هر تصویر باید حداکثر ۱۲ مگابایت باشد.');
    }
    if(remaining!==0n)throw Error('جمع جایگزین‌ها با اصل چک برابر نیست.');
    if(size>=74*1024**2)throw Error('حجم کل تصاویر باید کمتر از ۷۴ مگابایت باشد.');
  }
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
  if(f.method==="dialog")return;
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
      const b = $("button:not([type=button])", f);
      if (b) b.disabled = true;
    }
    return;
  }
  e.preventDefault();
  if (busy) return;
  busy = true;
  const b = $("button[type=submit]",f)||$("button:not([type=button])", f),
    text = b.textContent;
  b.disabled = true;
  b.textContent = "در حال پردازش…";
  clearTimeout(delay);
  controller?.abort();
  try {
    const payload=validate(f);

    const res = await checked(f.action, { method: "POST", body: payload });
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
    const result = await res.json();navigator.vibrate?.(10);
    try {
      localStorage.setItem(mount312+"ledger-update", Date.now().toString());
    } catch {}
    if(result.url){dirty=false;location.assign(result.url);return}
    const msg = result.msg || {
      new: "چک ثبت شد.",
      edit: "تغییرات ذخیره شد.",
      status: "وضعیت چک تغییر کرد.",
      delete: "چک حذف شد.",
    }[op];
    dirty = false;
    if (!popup.open) {
      location.assign(mount312+"/?sort=latest");
      return;
    }
    const back = returnTo || (op==="renew" ? "/check/"+result.id : null);
    returnTo = null;
    const newList = op === "new" && !$(".dash");
    const url = newList ? "/?page=ledger&sort=latest" : location.href;
    if (
      newList &&
      (!$("#results") || $("#filters [name=page]").value !== "ledger")
    ) {
      sessionStorage.setItem(mount312+"feedback", msg);
      location.assign(scoped312(url));
      return;
    }
    if (newList) history.replaceState(null, "", scoped312(url));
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
if (sessionStorage.getItem(mount312+"feedback")) {
  message(sessionStorage.getItem(mount312+"feedback"));
  sessionStorage.removeItem(mount312+"feedback");
}

let pending = false;
window.addEventListener("storage", (event) => {
  if (
    event.key !== mount312+"ledger-update" ||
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
    ['وضعیت چک را به‌روز کنید', 'روی موبایل، کارت را به چپ برای ویرایش یا به راست برای وضعیت بکشید. در جزئیات، تعویض، تمدید و سوابق در دسترس‌اند.'],
    ['مبلغ‌ها را از دید دیگران پنهان کنید','چشم بالای صفحه عددها را به خط تیره تبدیل می‌کند. برای نمایش دوباره، چشم خط‌خورده را بزنید. عکس، فایل خروجی و ربات تغییری نمی‌کنند.'],
    ['از تلگرام چک ثبت کنید','در ربات متصل، «ثبت چک» را بزنید. از دفتر چک و گزینه مدیریت می‌توانید چک را ویرایش، واگذار، وصول یا حذف کنید.'],
    ['قبل از سررسید باخبر شوید', 'در تنظیمات، ربات تلگرام را متصل و هشدارها را روشن کنید. فاصله پیگیری و ساعات سکوت را در اعلان‌ها و تعویق هر چک را در جزئیات مشخص کنید.'],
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
      const r = await fetch(mount312+'/tour/done',{...options,signal:stop.signal,method:'POST',body:new URLSearchParams({csrf:$('input',tour).value})});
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
function initParts30(){
 const parts=$('#parts30'),out=$('#balance30');if(!parts)return;
 let seq=0;
 function total(){const items=[...parts.children];$('[data-more]').disabled=items.length>=12;items.forEach((row,i)=>{$('legend',row).textContent='چک جایگزین '+(i+1).toLocaleString('fa-IR');$('[data-cut]',row).disabled=items.length===1});let balance=BigInt(out.dataset.total);for(const el of $$('[name^=amount]',parts)){
 const v=clean(el.value);if(!/^\d{1,18}$/.test(v)||BigInt(v)===0n){out.textContent='مبلغ هر ردیف را وارد کنید';return null}balance-=BigInt(v)}
 out.textContent=balance===0n?'✓ تراز است':(balance>0n?'مانده: ':'اضافه: ')+(balance>0n?balance:-balance).toLocaleString('fa-IR')+' ریال';return balance}
 function add(){if(parts.children.length>=12)return;const b=total(),el=$('#part30').content.firstElementChild.cloneNode(true);seq++;
 $('[name=row]',el).value=seq;if(b>0n)$('[name=amount]',el).value=b.toString();
 for(let x of $$('[name]:not([name=row])',el))x.name+=seq;
 $('[data-cut]',el).onclick=()=>{if(parts.children.length>1&&confirm('این جایگزین حذف شود؟')){el.remove();total();dirty=true}};
 parts.append(el);total();if(seq>1){dirty=true;$('input[required]',el).focus()}}
 parts.oninput=total;$('[data-more]').onclick=add;add()
}
initParts30();
(()=>{
 const mobile=matchMedia('(max-width:820px)'),pulse=()=>navigator.vibrate?.(12);
 let p,timer,prevent=0,held=false;
 const stop=()=>{clearTimeout(timer);p?.row?.classList.remove('swipe30');p=null};
 document.addEventListener('touchstart',e=>{
 held=false;stop();if(!mobile.matches||e.touches.length!==1||busy||loading||e.target.closest('input,textarea,select,button,.tool,.dock,#drawer'))return;
 const row=e.target.closest('tr[data-id]'),head=e.target.closest('#popup .modalhead'),pull=!document.querySelector('dialog[open]')&&!scrollY&&!!$('#filters');
 if(!row&&!head&&!pull)return;
 let a=e.touches[0];p={row,head,pull,x:a.clientX,y:a.clientY};
 if(row)timer=setTimeout(()=>{if(!p||busy)return;stop();held=true;prevent=Date.now()+500;pulse();
 const article=document.createElement('article');article.className='sheet mini';article.innerHTML='<div class="modalhead"><h2 id="modal-title">عملیات سریع</h2><a href="/" data-close class="tool">×</a></div><div class="pad stack"></div>';
 for(const a of $$('.actions a',row)){let link=a.cloneNode(true);link.className='btn light';$('span',link).hidden=false;$('.pad',article).append(link)}
 popup.replaceChildren(article);popup.showModal()},540)
 },{passive:true});
 document.addEventListener('touchmove',e=>{if(!p)return;if(e.touches.length!==1)return stop();const a=e.touches[0],dx=a.clientX-p.x,dy=a.clientY-p.y;
 if(Math.abs(dx)+Math.abs(dy)>10)clearTimeout(timer);
 if(p.row&&Math.abs(dx)>25&&Math.abs(dx)>2*Math.abs(dy))p.row.classList.add('swipe30');
 if(p.pull&&dy>10&&Math.abs(dx)<dy/2&&e.cancelable)e.preventDefault()
 },{passive:false});
 document.addEventListener('touchcancel',stop);
 document.addEventListener('touchend',e=>{if(held){if(e.cancelable)e.preventDefault();held=false;prevent=Date.now()+380}}, {capture:true,passive:false});
 document.addEventListener('touchend',async e=>{if(!p)return;let {x,y,row,head,pull}=p;stop();let a=e.changedTouches[0],dx=a.clientX-x,dy=a.clientY-y;
 if(row&&Math.abs(dx)>72&&Math.abs(dx)>2*Math.abs(dy)){prevent=Date.now()+400;pulse();openSheet('/check/'+row.dataset.id+(dx<0?'/edit':'/status'))}
 else if(dy>95&&Math.abs(dx)<dy/2){if(head)cancel();else if(pull&&!busy&&!dirty){message('در حال تازه‌سازی…');if(await refresh(location.href,true)){pulse();message('فهرست تازه شد.')}}}
 });
 document.addEventListener('click',e=>{if(Date.now()<prevent&&e.sourceCapabilities?.firesTouchEvents){e.preventDefault();e.stopImmediatePropagation()}},true)
})();

;(()=>{
 const reveal=$('#reveal33');
 if(reveal)reveal.onclick=()=>{
  const field=reveal.form.elements.password,show=field.type==='password';
  field.type=show?'text':'password'; reveal.textContent=show?'پنهان':'نمایش';reveal.setAttribute('aria-pressed',String(show));
 };
 if(!document.body.classList.contains('shell'))return;
 const months='فروردین اردیبهشت خرداد تیر مرداد شهریور مهر آبان آذر دی بهمن اسفند'.split(' '),week='شنبه یکشنبه دوشنبه سه‌شنبه چهارشنبه پنجشنبه جمعه'.split(' ');
 const fa=x=>String(x).replace(/\d/g,n=>'۰۱۲۳۴۵۶۷۸۹'[n]),pad=n=>String(n).padStart(2,'0');
 const leap=y=>[1,5,9,13,17,22,26,30].includes(y%33),limit=(y,m)=>m<7?31:m<12||leap(y)?30:29;
 // Use the same 33-year cycle as the server's jdatetime library.
 const jan=[4];for(let y=1200;y<1600;y++)jan.push((jan.at(-1)+1+Number(leap(y)))%7);
 const picker=document.createElement('dialog');picker.id='jal33';picker.setAttribute('aria-label','انتخاب تاریخ شمسی');
 picker.innerHTML=`<div class="jhead"><strong></strong><button type="button" aria-label="بستن تقویم">×</button></div><div class="jnav"><button aria-label="ماه قبل">→</button><select aria-label="ماه"></select><select aria-label="سال"></select><button aria-label="ماه بعد">←</button></div><div class="jdesc35" aria-live="polite"></div><div class="jweek">${week.map((w,i)=>`<span title="${w}">${['ش','ی','د','س','چ','پ','ج'][i]}</span>`).join('')}</div><div class="jdays"></div><label hidden>ساعت تهران<input type="time" required></label><div class="jfoot"><button>امروز</button><button>پاک کردن</button><button data-plus="1">فردا</button><button data-plus="7">۷ روز بعد</button><button data-plus="30">۳۰ روز بعد</button></div>`;
 document.body.append(picker);
 const [month,year]=$$('select',picker),[prev,next]=$$('.jnav button',picker),[now,clear]=$$('.jfoot button',picker),time=$('input',picker),grid=$('.jdays',picker);
 months.forEach((n,i)=>month.add(new Option(fa(pad(i+1))+' · '+n,i+1)));
 let el,selected,y,m,today;
 function choose(v){
  if(v&&el.name==='custom'){
    if(!time.reportValidity())return;
    v+=' '+time.value;el.form.elements.op.value='custom';
  }
  el.value=fa(v);picker.close();for(const type of ['input','change'])el.dispatchEvent(new Event(type,{bubbles:true}));
 }
 function draw(){
  year.value=y;month.value=m;prev.disabled=y===1200&&m===1;next.disabled=y===1600&&m===12;
  $('.jdesc35',picker).textContent=months[m-1]+' '+fa(y)+'  •  '+fa(limit(y,m))+' روز';
  let offset=(jan[y-1200]+Math.min(m-1,6)*31+Math.max(0,m-7)*30)%7;
  const fragment=document.createDocumentFragment();for(let i=0;i<offset;i++)fragment.append(document.createElement('span'));
  for(let d=1;d<=limit(y,m);d++){
    const b=document.createElement('button'),value=`${y}/${pad(m)}/${pad(d)}`;
    b.textContent=fa(d);b.dataset.day=value;b.disabled=el.name==='changed'&&value>today;b.setAttribute('aria-label',fa(`${week[(offset+d-1)%7]} ${d} ${months[m-1]} ${y}`));
    if(value===today)b.setAttribute('aria-current','date');b.setAttribute('aria-pressed',String(value===selected));b.onclick=()=>choose(value);fragment.append(b);
  }grid.replaceChildren(fragment);
 }
 function open(field){
  el=field;today=document.body.dataset.day;
  const dt=new Intl.DateTimeFormat('en-US',{timeZone:'Asia/Tehran',year:'numeric',month:'numeric',day:'numeric'}).formatToParts(new Date());
  const part=k=>Number(dt.find(a=>a.type===k).value);
  let delta=Math.floor((Date.UTC(part('year'),part('month')-1,part('day'))-Date.parse(document.body.dataset.tehran))/86400000);
  let [ty,tm,td]=today.split('/').map(Number);
  if(delta>0&&delta<366){while(delta--){if(++td>limit(ty,tm)){td=1;if(++tm>12){tm=1;ty++}}}today=`${ty}/${pad(tm)}/${pad(td)}`}
  if(!year.length)for(let n=1200;n<=1600;n++)year.add(new Option(fa(n),n));
  const [raw,hour]=digits(el.value.trim()).split(/\s+/),[a,b,d]=raw.split(/[\/-]/).map(Number);
  selected=a>=1200&&a<=1600&&b>=1&&b<=12&&d>=1&&d<=limit(a,b)?`${a}/${pad(b)}/${pad(d)}`:'';
  [y,m]=(selected||today).split('/').map(Number);
  $('.jhead strong',picker).textContent=el.closest('label')?.firstChild?.textContent.trim()||'انتخاب تاریخ';
  for(const btn of $$('[data-plus]',picker)){
    const n=+btn.dataset.plus,past=el.name==='changed';
    btn.textContent=n===1?(past?'دیروز':'فردا'):fa(n)+(past?' روز قبل':' روز بعد');
  }time.parentElement.hidden=el.name!=='custom';time.value=hour||'09:00';clear.hidden=el.required;draw();picker.showModal();
 }
 function shift35(value,offset){
   let [a,b,d]=value.split('/').map(Number);d+=offset;
   while(d>limit(a,b)){d-=limit(a,b);if(++b===13){b=1;a++}}
   while(d<1){if(--b===0){b=12;a--}d+=limit(a,b)}
   return a>=1200&&a<=1600?`${a}/${pad(b)}/${pad(d)}`:'';
 }
 for(const b of $$('[data-plus]',picker))b.onclick=()=>choose(shift35(today,(el.name==='changed'?-1:1)*Number(b.dataset.plus)));
 grid.onkeydown=e=>{const step={ArrowLeft:1,ArrowRight:-1,ArrowUp:-7,ArrowDown:7}[e.key];if(!step||!e.target.dataset.day)return;e.preventDefault();const target=shift35(e.target.dataset.day,step);if(!target||(el.name==='changed'&&target>today))return;[y,m]=target.split('/').map(Number);draw();$(`[data-day="${target}"]`,grid).focus()};
 let sx,sy;grid.ontouchstart=e=>{sx=e.touches[0].clientX;sy=e.touches[0].clientY};grid.ontouchend=e=>{const dx=e.changedTouches[0].clientX-sx;if(Math.abs(dx)>65&&Math.abs(e.changedTouches[0].clientY-sy)<35){e.preventDefault();(dx>0?next:prev).click()}};
 prev.onclick=()=>{if(--m<1){m=12;y--}draw()};next.onclick=()=>{if(++m>12){m=1;y++}draw()};
 year.onchange=()=>{y=+year.value;draw()};month.onchange=()=>{m=+month.value;draw()};
 now.onclick=()=>choose(today);clear.onclick=()=>choose('');$('.jhead button',picker).onclick=()=>picker.close();
 const sel='input[name^="issued"],input[name^="due"],input[name="start"],input[name="end"],input[name="changed"],input[name="custom"],input[data-k="issued"],input[data-k="due"]';
 function enhance(root){
  for(const f of root.querySelectorAll(sel)){
   if(f.closest('.date33')||f.type==='hidden'||!/^(issued\d*|due\d*|start|end|changed|custom)$/.test(f.name||f.dataset.k))continue;
   const holder=document.createElement('span'),button=document.createElement('button');holder.className='date33';button.type='button';button.setAttribute('aria-haspopup','dialog');button.setAttribute('aria-label','تقویم شمسی • '+(f.closest('label')?.firstChild?.textContent.trim()||'تاریخ'));button.innerHTML='<svg class="ico" aria-hidden="true"><use href="/static/icons.svg#calendar-days"/></svg>';
   button.onclick=()=>open(f);f.dir='ltr';f.before(holder);holder.append(f,button);
  }
 }
 enhance(document);new MutationObserver(changes=>{for(const c of changes)for(const n of c.addedNodes)if(n.nodeType===1&&!picker.contains(n)&&n.querySelector('input'))enhance(n)}).observe(document.body,{childList:true,subtree:true});
})();
;(()=>{
 const fa35=n=>String(n).replace(/\d/g,d=>'۰۱۲۳۴۵۶۷۸۹'[d]);
 const mail=$('.again35');
 if(mail){
   const end=Date.now()+Number(mail.dataset.wait)*1000,b=$('button',mail);
   function tick(){const left=Math.max(0,Math.ceil((end-Date.now())/1000));const box=mail.querySelector('.repeat414');if(box)box.hidden=left>0;b.disabled=left>0;b.textContent=left?'ارسال مجدد • '+fa35(String(Math.floor(left/60)).padStart(2,'0')+':'+String(left%60).padStart(2,'0')):'ارسال مجدد کد';if(left)setTimeout(tick,500)}
   tick();return;
 }
 if(!$('.sel35'))return;
 const chosen=new Map();
 function update(){
  const bar=$('.sel35');if(!bar)return;
  const boxes=$$('#results .pick35'),all=$('#all35');let n=0;
  for(const box of boxes){const key=box.closest('tr').dataset.id;if(chosen.has(key)&&chosen.get(key)!==box.value){chosen.delete(key);message('یک چک تغییر کرده؛ آن را دوباره انتخاب کنید.')}box.checked=chosen.has(key);n+=+box.checked;box.closest('tr').classList.toggle('picked35',box.checked)}
  all.disabled=!boxes.length;all.checked=!!n&&n===boxes.length;all.indeterminate=n>0&&n<boxes.length;
  $('strong',bar).textContent=chosen.size?fa35(chosen.size)+' چک انتخاب‌شده':'';
  for(const b of $$('[data-out]',bar))b.hidden=!chosen.size;
  for(const a of $$('#results .sectionhead a.btn'))a.hidden=!!chosen.size;
 }
 function toggle(box,on){const id=box.closest('tr').dataset.id;if(!on)chosen.delete(id);else if(chosen.size<500)chosen.set(id,box.value);else message('هر بار تا ۵۰۰ چک انتخاب کنید.')}
 document.addEventListener('change',e=>{
  if(e.target.matches('.pick35'))toggle(e.target,e.target.checked);
  else if(e.target.id==='all35')for(const b of $$('#results .pick35'))toggle(b,e.target.checked);
  else return;update();
 });
 document.addEventListener('click',async e=>{
  const link=e.target.closest('#results .pager a');if(link){e.preventDefault();if(await refresh(link.href,true))$('.sel35').scrollIntoView({block:'center'});return}
  const b=e.target.closest('[data-out]');if(!b)return;
  if(b.dataset.out==='reset'){chosen.clear();update();return}
  if(!chosen.size||b.disabled)return;
  const data=new URLSearchParams({csrf:document.body.dataset.token});data.set('changes',$('.sel35 [data-mode36]').value);for(const pair of chosen.values())data.append('selected',pair);
  await issuePDF313(b,'/invoice/pdf',{method:'POST',body:data},b.dataset.out==='pdf',$$('.sel35 button'));
 });
 update();new MutationObserver(changes=>{if(changes.some(c=>[...c.addedNodes].some(n=>n.id==='results'||n.tagName==='MAIN')))update()}).observe(document.body,{childList:true,subtree:true});
})();
;(()=>{
 function sync(scope){
  const mode=scope.querySelector('[data-mode36]');if(!mode)return;
  for(const a of scope.querySelectorAll('a[href^="/invoice/pdf"],a[href^="/demo/invoice/pdf"]')){
   const url=new URL(a.href);if(mode.value)url.searchParams.set('changes',mode.value);else url.searchParams.delete('changes');
   if(a.href!==url.href)a.setAttribute("href",url.pathname+url.search);
  }
 }
 document.addEventListener('change',e=>{if(e.target.matches('[data-mode36]'))sync(e.target.closest('article.sheet')||document.querySelector('main')||document)});
 document.addEventListener('tisa:results',()=>sync(document.querySelector('main')));
})();

let sending313=false;
async function issuePDF313(trigger,source,opts,download,buttons){
 if(sending313)return;
 sending313=true;
 const tab=download?null:window.open('about:blank','_blank');
 try{
  if(tab){tab.opener=null;tab.document.documentElement.dir='rtl';tab.document.body.textContent='در حال آماده‌سازی فاکتور…'}
  for(const b of buttons){b.setAttribute('aria-busy','true');if(b.tagName==='BUTTON')b.disabled=true}
  const response=await checked(source,opts);
  if(!response.headers.get('content-type')?.includes('application/pdf'))throw Error('فاکتور آماده نشد. صفحه را تازه کنید.');
  const blob=await response.blob();if(await blob.slice(0,5).text()!=='%PDF-')throw Error('فایل چاپ کامل نیست.');
  const url=URL.createObjectURL(blob);
  if(tab&&!tab.closed)tab.location.replace(url);
  else{const a=document.createElement('a');a.href=url;a.download=mount312?'Tisa-SAMPLE.pdf':'Tisa-selected.pdf';document.body.append(a);a.click();a.remove()}
  setTimeout(()=>URL.revokeObjectURL(url),180000);
  if(mount312){const dialog=$('#samplePrint');if(dialog&&!dialog.open)dialog.showModal()}
 }catch(err){tab?.close();error(explain(err))}
 finally{sending313=false;for(const b of buttons){b.removeAttribute('aria-busy');if(b.tagName==='BUTTON')b.disabled=false}}
}
if(mount312){
 document.addEventListener('click',e=>{
  const a=e.target.closest('a[href]');if(!a||e.defaultPrevented)return;
  const url=new URL(a.href);
  if(url.origin!==location.origin||!(url.pathname==='/demo/invoice/pdf'||(url.pathname.startsWith('/demo/exchanges/')&&url.searchParams.has('pdf'))))return;
  e.preventDefault();issuePDF313(a,url.href,{},url.searchParams.has('download'),[a]);
 });
}
;document.querySelectorAll('.guard414').forEach(box=>{
 const btn=box.querySelector('.renew414'),form=btn.form,field=form.elements.captcha,status=box.querySelector('small');
 field.addEventListener('input',()=>{field.value=field.value.replace(/[^0-9۰-۹٠-٩]/g,'')});
 btn.addEventListener('click',async()=>{
  btn.disabled=true;status.textContent='در حال دریافت تصویر…';
  try{
   const res=await fetch('/auth/challenge',{method:'POST',headers:{Accept:'application/json'},body:new URLSearchParams({csrf:form.elements.csrf.value,mode:box.dataset.mode})});
   if(!res.ok)throw Error(res.status===429?'درخواست زیاد است. کمی صبر کنید.':'تصویر دریافت نشد. صفحه را تازه کنید.');
   const data=await res.json();form.elements.ticket.value=data.ticket;box.querySelector('img').src=data.picture;field.value='';status.textContent='تصویر تازه شد.';field.focus();
  }catch(e){status.textContent=e.message||'اتصال را بررسی کنید.'}finally{btn.disabled=false}
 });
});
;{const a=document.querySelector('[data-login420]');if(a){a.onclick=e=>{if(a.ariaBusy==='true'){e.preventDefault();return}if(e.ctrlKey||e.metaKey||e.shiftKey)return;a.ariaBusy='true';a.querySelector('span').textContent='در حال اتصال…'};addEventListener('pageshow',()=>{a.ariaBusy='false';a.querySelector('span').textContent='ادامه با گوگل'})}}
