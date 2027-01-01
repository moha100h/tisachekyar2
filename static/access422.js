const mount312=document.body.dataset.root||'';
const scoped312=u=>mount312&&typeof u==='string'&&u.startsWith('/')&&!u.startsWith('/demo/')?mount312+u:u;
const $ = (s, root = document) => root.querySelector(s),
  $$ = (s, root = document) => Array.from(root.querySelectorAll(s)),
  popup = $("#popup"),
  toast = $("#toast"),
  zoom = $("#zoom");
const csrf=document.body.dataset.token;
const post=async(url,data={})=>{
 let body=data instanceof FormData?data:new URLSearchParams(data);body.set('csrf',csrf);
 const r=await fetch(scoped312(url),{method:'POST',body,headers:{'X-Tisa':'1'}});
 if(r.redirected){location.assign(r.url);return {}}
 const res=await r.json().catch(()=>({}));if(res.review && confirm('هشدار ثبت گروهی\n'+res.error+'\nتأیید و ثبت همه؟')){body.set('ack',res.review);return post(url,body)}if(!r.ok)throw Error(res.error||'درخواست انجام نشد؛ دوباره تلاش کنید.');return res;
};
const from64=x=>Uint8Array.from(atob(x.replace(/-/g,'+').replace(/_/g,'/')),x=>x.charCodeAt(0));
const to64=x=>btoa(String.fromCharCode(...new Uint8Array(x))).replace(/\+/g,'-').replace(/\//g,'_').replace(/=+$/,'');
async function key(b){
 if(!window.PublicKeyCredential)throw Error('ورود با کلید به مرورگر سازگار و HTTPS نیاز دارد.');
 const op=b.dataset.pass;const {publicKey:p}=await post('/credential/'+op,op==='get'?{email:b.form.elements.email.value}:new FormData(b.form));if(!p)return;
 p.challenge=from64(p.challenge);if(p.user)p.user.id=from64(p.user.id);for(const x of [...p.allowCredentials||[],...p.excludeCredentials||[]])x.id=from64(x.id);
 const c=await navigator.credentials[op]({publicKey:p});const response={};for(const k of ['attestationObject','clientDataJSON','authenticatorData','signature','userHandle'])if(c.response[k])response[k]=to64(c.response[k]);
 const result=await post('/credential/finish',{data:JSON.stringify({id:c.id,type:c.type,rawId:to64(c.rawId),response,clientExtensionResults:{}})});if(result.next)location.assign(result.next)
}
 const reveal=$('#reveal33');
 if(reveal)reveal.onclick=()=>{
  const field=reveal.form.elements.password,show=field.type==='password';
  field.type=show?'text':'password'; reveal.textContent=show?'پنهان':'نمایش';reveal.setAttribute('aria-pressed',String(show));
 };
;(()=>{
 const fa35=n=>String(n).replace(/\d/g,d=>'۰۱۲۳۴۵۶۷۸۹'[d]);
 const mail=$('.again35');
 if(mail){
   const end=Date.now()+Number(mail.dataset.wait)*1000,b=$('button',mail);
   function tick(){const left=Math.max(0,Math.ceil((end-Date.now())/1000));const box=mail.querySelector('.repeat414');if(box)box.hidden=left>0;b.disabled=left>0;b.textContent=left?'ارسال مجدد • '+fa35(String(Math.floor(left/60)).padStart(2,'0')+':'+String(left%60).padStart(2,'0')):'ارسال مجدد کد';if(left)setTimeout(tick,500)}
   tick();return;
 }
})();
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

try{document.body.classList.toggle('night',localStorage.getItem('ti-night')==='1')}catch{}
const pass=$('[data-pass]');if(pass)pass.onclick=async()=>{
 pass.disabled=true;
 try{await key(pass)}catch(e){toast.hidden=false;toast.textContent=e.name==='NotAllowedError'?'درخواست لغو شد یا زمان آن پایان یافت.':e.message}finally{pass.disabled=false}
};
let sending=false;
document.addEventListener('submit',e=>{
 if(sending||e.target.querySelector('.renew414:disabled')){e.preventDefault();return}
 sending=true;const b=e.submitter||$('button:not([type=button])',e.target);
 if(b){b.dataset.saved=b.textContent;b.disabled=true;b.textContent='در حال بررسی…'}
});
addEventListener('pageshow',e=>{sending=false;for(const b of $$('[data-saved]')){b.disabled=false;b.textContent=b.dataset.saved;delete b.dataset.saved}if(e.persisted&&$('.again35'))location.reload()});
