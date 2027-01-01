(()=>{
const csrf=document.body.dataset.token;
if($('#findHelp')){
 const norm=s=>s.replace(/ي/g,'ی').replace(/ك/g,'ک').replace(/[\s‌]/g,'').toLowerCase();
 const chapters=$$('.manual details').map(x=>[x,norm(x.textContent)]);
 $('#findHelp').oninput=e=>{const term=norm(e.target.value);let count=0;for(const [x,text] of chapters){x.hidden=!text.includes(term);if(!x.hidden)count++}$('#noHelp').hidden=!!count};
}
const post=async(url,data={})=>{
 let body=data instanceof FormData?data:new URLSearchParams(data);body.set('csrf',csrf);
 const r=await fetch(scoped312(url),{method:'POST',body,headers:{'X-Tisa':'1'}});
 if(r.redirected){location.assign(r.url);return {}}
 const res=await r.json().catch(()=>({}));if(res.review && confirm('هشدار ثبت گروهی\n'+res.error+'\nتأیید و ثبت همه؟')){body.set('ack',res.review);return post(url,body)}if(!r.ok)throw Error(res.error||'درخواست انجام نشد؛ دوباره تلاش کنید.');return res;
};
const pref=k=>localStorage.getItem(mount312+'ti-'+k),set=(k,v)=>localStorage.setItem(mount312+'ti-'+k,v);
const theme=()=>{document.body.classList.toggle('night',pref('night')==='1');document.body.classList.toggle('masked',pref('mask')==='1')};theme();
function amounts(){
 const toman=pref('unit')==='تومان';const unit=toman?'تومان':'ریال';
 for(const el of $$('[data-amt]')){
  let n=BigInt(el.dataset.amt);let text=(toman?n/10n:n).toLocaleString('fa-IR');if(toman&&n%10n)text+='٫'+(n%10n).toLocaleString('fa-IR');el.toggleAttribute('data-long',text.length>16);if(document.body.classList.contains('masked'))text='— — —';if(text!==el.textContent)el.textContent=text;
 }
 for(const el of $$('[data-unit]'))if(el.textContent!==unit)el.textContent=unit;
 for(const el of $$('input[name=amount]'))if(!el.parentElement.querySelector('.letters')){let a=document.createElement('small');a.className='letters';el.after(a);words(el)}
}
const small='صفر یک دو سه چهار پنج شش هفت هشت نه ده یازده دوازده سیزده چهارده پانزده شانزده هفده هجده نوزده'.split(' '),tens='- - بیست سی چهل پنجاه شصت هفتاد هشتاد نود'.split(' '),hundreds='- صد دویست سیصد چهارصد پانصد ششصد هفتصد هشتصد نهصد'.split(' '),powers=['','هزار','میلیون','میلیارد','تریلیون','کوادریلیون'];
function words(el){let s=clean(el.value),out=[];if(/^\d{1,18}$/.test(s))for(let i=0;s.length;i++,s=s.slice(0,-3)){let n=Number(s.slice(-3));if(!n)continue;let a=[];if(n>=100)a.push(hundreds[Math.floor(n/100)]);n%=100;if(n>=20){a.push(tens[Math.floor(n/10)]);n%=10}if(n)a.push(small[n]);out.unshift((a.join(' و ')+' '+powers[i]).trim())}el.parentElement.querySelector('.letters').textContent=out.length?out.join(' و ')+' ریال':''}
if(!$('#mask'))amounts();new MutationObserver(ms=>{if(ms.some(m=>[...m.addedNodes].some(n=>n.nodeType===1&&(n.matches('[data-amt],[data-unit],input[name=amount]')||n.querySelector('[data-amt],[data-unit],input[name=amount]')))))amounts()}).observe(document.body,{subtree:true,childList:true});
document.addEventListener('input',e=>{if(e.target.name==='amount')words(e.target)});
function eye(notify=false){
 const button=$('#mask');if(!button)return;
 const hidden=pref('mask')==='1';theme();amounts();
 button.setAttribute('aria-pressed',String(hidden));button.title=hidden?'نمایش مبالغ':'پنهان کردن مبالغ';button.setAttribute('aria-label',button.title);
 $('span',button).textContent=hidden?'مخفی':'مبالغ';
 if(notify)message(hidden?'مبلغ‌ها در پنل مخفی شدند. چاپ و خروجی‌ها همچنان مبلغ دارند.':'مبلغ‌ها دوباره نمایش داده می‌شوند.');
}
eye();if($('#mask'))$('#mask').onclick=()=>{set('mask',pref('mask')==='1'?'0':'1');eye(true)};
window.addEventListener('storage',e=>{if(e.key===mount312+'ti-mask')eye();if(e.key===mount312+'ti-night'){theme();if($('#night'))$('#night').checked=pref('night')==='1'}if(e.key===mount312+'ti-unit'){amounts();if($('#currency'))$('#currency').value=pref('unit')||'ریال'}});
if($('#night')){let n=$('#night'),u=$('#currency');n.checked=pref('night')==='1';n.onchange=()=>{set('night',n.checked?'1':'0');theme()};u.value=pref('unit')||'ریال';u.onchange=()=>{set('unit',u.value);amounts()}}
document.addEventListener('change',e=>{if(e.target.name==='star')filter()});
const from64=x=>Uint8Array.from(atob(x.replace(/-/g,'+').replace(/_/g,'/')),x=>x.charCodeAt(0));
const to64=x=>btoa(String.fromCharCode(...new Uint8Array(x))).replace(/\+/g,'-').replace(/\//g,'_').replace(/=+$/,'');
async function key(b){
 if(!window.PublicKeyCredential)throw Error('ورود با کلید به مرورگر سازگار و HTTPS نیاز دارد.');
 const op=b.dataset.pass;const {publicKey:p}=await post('/credential/'+op,op==='get'?{email:b.form.elements.email.value}:new FormData(b.form));if(!p)return;
 p.challenge=from64(p.challenge);if(p.user)p.user.id=from64(p.user.id);for(const x of [...p.allowCredentials||[],...p.excludeCredentials||[]])x.id=from64(x.id);
 const c=await navigator.credentials[op]({publicKey:p});const response={};for(const k of ['attestationObject','clientDataJSON','authenticatorData','signature','userHandle'])if(c.response[k])response[k]=to64(c.response[k]);
 const result=await post('/credential/finish',{data:JSON.stringify({id:c.id,type:c.type,rawId:to64(c.rawId),response,clientExtensionResults:{}})});if(result.next)location.assign(result.next)
}
async function push(enable){
 if(!('PushManager' in window)||!('serviceWorker' in navigator))throw Error('برای اعلان، اپ را روی گوشی نصب کرده و از HTTPS استفاده کنید.');
 if(enable&&await Notification.requestPermission()!=='granted')throw Error('اجازه اعلان داده نشد.');
 const reg=await navigator.serviceWorker.ready;let sub=await reg.pushManager.getSubscription();
 if(!enable){if(sub)await sub.unsubscribe();await post('/push',{remove:'1'});return message('اعلان قطع شد.')}
 const {key}=await (await fetch('/push')).json();if(!sub)sub=await reg.pushManager.subscribe({userVisibleOnly:true,applicationServerKey:from64(key)});
 await post('/push',{sub:JSON.stringify(sub)});message('اعلان گوشی فعال شد.')
}
const feedback=t=>{if(popup.open){let a=$('.feedback26',popup);if(!a){a=document.createElement('small');a.className='feedback26';$('.tools26',popup).after(a)}a.textContent=t}else message(t)};
document.addEventListener('click',async e=>{
 const b=e.target.closest('[data-pass],[data-code],[data-op],[data-copy],[data-star],[data-share],[data-forget],#storeFilter,[data-push]');if(!b)return;e.preventDefault();if(b.disabled)return;b.disabled=true;
 try{
 const d=b.dataset;
 if(d.pass)await key(b);
 if(d.push)await push(d.push==='yes');
 if('code'in d){await post('/security',{op:'code'});message('کد تأیید به ایمیل ارسال شد. اعتبار: ۵ دقیقه. اگر پیام نرسید، پوشهٔ هرزنامه (Spam / Junk) را بررسی کنید.')}
 if(d.op&&confirm(b.textContent+'؟')){b.form.elements.op.value=d.op;b.form.requestSubmit()}
 if(d.copy){await navigator.clipboard.writeText(d.copy);feedback('شناسه کپی شد.')}
 if(d.share&&mount312&&!d.share.startsWith("نمونه آزمایشی تیسا"))d.share='نمونه آزمایشی تیسا • فاقد اعتبار مالی\n'+d.share;
 if(d.share&&confirm('این اطلاعات به اشتراک گذاشته شود؟\n'+d.share)){if(navigator.share)await navigator.share({text:d.share});else{await navigator.clipboard.writeText(d.share);feedback('خلاصه برای ارسال کپی شد.')}}
 if(d.star){let on=b.getAttribute('aria-pressed')!=='true';await post('/mark/'+d.star,{on:on?'1':'0'});b.setAttribute('aria-pressed',String(on));b.textContent=on?'★ حذف نشان':'☆ نشان کردن';if($('#filters'))filter()}
 if(d.forget&&confirm('فیلتر حذف شود؟')){await post('/filters',{remove:'1',label:d.forget});filter()}
 if(b.id==='storeFilter'){let label=prompt('نام فیلتر (نام تکراری جایگزین می‌شود)');if(label?.trim()){let form=new FormData($('#filters'));form.set('label',label);await post('/filters',form);filter()}}
 }catch(e){if(e.name!=='AbortError')feedback(e.name==='NotAllowedError'?'مجوز داده نشد یا زمان عملیات تمام شد.':e.message)}finally{b.disabled=false}
});
if($('#batch')){
 const group=$('#items'),rows=()=>[...group.children];
 function sum(){let n=0n,valid=true;for(const el of $$('[data-k=amount]',group)){let v=clean(el.value);if(!/^\d{1,18}$/.test(v)||BigInt(v)<=0n)valid=false;else n+=BigInt(v)}
 $('#rows322').textContent=group.children.length.toLocaleString('fa-IR')+' چک • جمع اسمی';$('#total322').textContent=valid?n.toLocaleString('fa-IR')+' ریال':'مبلغ‌ها را کامل کنید'}
 function refresh(){rows().forEach((r,i)=>{$('legend',r).textContent='چک '+(i+1).toLocaleString('fa-IR');$('[data-remove-row]',r).hidden=group.children.length===1});sum()}
 group.oninput=e=>{if(e.target.dataset.k==='amount')sum()};
 function add(){if(group.children.length>=500)return message('حداکثر ۵۰۰ ردیف');let row=$('#batchRow').content.firstElementChild.cloneNode(true);let last=group.lastElementChild;
 if(last)for(let x of $$('[data-k]',row))if(!['num','sayad'].includes(x.dataset.k))x.value=$(`[data-k=${x.dataset.k}]`,last).value;
 const file=$('[type=file]',row),img=$('img',row),reset=$('[data-clear]',row);let url;
 function clear(){if(url)URL.revokeObjectURL(url);url=null;if(file){file.value='';img.removeAttribute('src');img.hidden=reset.hidden=true;file.nextElementSibling.textContent='تا ۱۲ مگابایت • JPG، PNG یا WebP'}}
 if(file){reset.onclick=clear;file.onchange=()=>{const f=file.files[0];if(!f)return clear();if(f.size>12582912||!f.size){clear();return message('تصویر معتبر تا ۱۲ مگابایت انتخاب کنید')}if(url)URL.revokeObjectURL(url);url=URL.createObjectURL(f);img.src=url;img.hidden=reset.hidden=false;file.nextElementSibling.textContent=f.name}}
 $('[data-remove-row]',row).onclick=()=>{if(group.children.length>1&&confirm('این ردیف حذف شود؟')){clear();row.remove();refresh()}};group.append(row);refresh();if(last)$('[data-k=num]',row).focus()}
 add();$('#addRow').onclick=add;
 for(let f of [$('#batch'),$('#import26')])f.addEventListener('submit',async e=>{e.preventDefault();e.stopPropagation();if(busy)return;let fd=new FormData(f),bytes=0;
 if(f.id==='batch'){let items=rows().map((r,i)=>{let file=$('[type=file]',r)?.files[0];if(file){bytes+=file.size;fd.set('pic'+(i+1),file)}return Object.fromEntries($$('[data-k]',r).map(x=>[x.dataset.k,x.value]))});if(bytes>72*1024**2)return message('جمع تصاویر بیشتر از ۷۲ مگابایت است.');fd.set('items',JSON.stringify(items))}
 if(!confirm('همه ردیف‌ها ثبت شوند؟'))return;busy=true;const btn=e.submitter||$('button:not([type])',f),label=btn.textContent;btn.textContent='در حال ثبت…';f.inert=true;
 try{const data=await post('/batch',fd);if(data.ok){location.assign(mount312+'/?page=ledger&sort=latest');return}}catch(err){message(err.message)}finally{busy=false;f.inert=false;btn.textContent=label}})
}
let install;
window.addEventListener('beforeinstallprompt',e=>{e.preventDefault();install=e});
if($('#install26'))$('#install26').onclick=async()=>{if(install){await install.prompt();install=null}else $('#installTip').textContent=matchMedia('(display-mode: standalone)').matches?'برنامه نصب شده است.':'از منوی مرورگر گزینه Install app یا در Safari دکمه اشتراک‌گذاری و سپس Add to Home Screen را انتخاب کنید. HTTPS معتبر لازم است.'};
const offline=document.createElement('div');offline.id='offline26';offline.textContent='ارتباط قطع است؛ ثبت اطلاعات به اینترنت نیاز دارد.';document.body.append(offline);let connection=()=>offline.hidden=navigator.onLine;window.addEventListener('online',connection);window.addEventListener('offline',connection);connection();
if(!mount312&&'serviceWorker'in navigator)navigator.serviceWorker.register('/sw.js').then(r=>{const offer=()=>{if(!r.waiting||!navigator.serviceWorker.controller)return;const btn=document.createElement('button');btn.id='upgrade26';btn.textContent='نسخه تازه • به‌روزرسانی';btn.onclick=()=>{if(!busy&&!dirty&&confirm('پس از ذخیره فرم‌ها، نسخه جدید بارگذاری شود؟')){navigator.serviceWorker.addEventListener('controllerchange',()=>location.reload(),{once:true});r.waiting.postMessage('activate')}};document.body.append(btn)};offer();r.addEventListener('updatefound',()=>{const w=r.installing;w?.addEventListener('statechange',()=>{if(w.state==='installed')offer()})})}).catch(()=>{});
const timeout=Number(document.body.dataset.idle)*60000;
if(timeout){let last=Date.now(),sync=last;const check=()=>{if(Date.now()-last>=timeout){document.documentElement.classList.add('blocked');location.replace('/lock');return false}return true};setInterval(check,5000);document.addEventListener('visibilitychange',check);for(let ev of ['keydown','pointerdown','wheel'])document.addEventListener(ev,e=>{if(!e.isTrusted||!check())return;last=Date.now();if(last-sync>45000){sync=last;post('/alive').catch(()=>{})}},{passive:true})}
})();
