const $=s=>document.querySelector(s),all=s=>[...document.querySelectorAll(s)];
const menu=$('#sitePanel'),hamb=$('#hamb'),compact=matchMedia('(max-width:1000px)');let closing;
function finishNav(){clearTimeout(closing);menu.classList.remove('ready');if(menu.open)menu.close();hamb.setAttribute('aria-expanded','false');document.documentElement.classList.remove('navLock')}
function closeNav(){menu.classList.remove('ready');clearTimeout(closing);closing=setTimeout(finishNav,matchMedia('(prefers-reduced-motion:reduce)').matches?0:185)}
hamb.onclick=()=>{if(menu.open)return;menu.showModal();document.documentElement.classList.add('navLock');hamb.setAttribute('aria-expanded','true');menu.getBoundingClientRect();menu.classList.add('ready')};
$('#closeSite').onclick=closeNav;menu.oncancel=e=>{e.preventDefault();closeNav()};menu.onclick=e=>{if(e.target===menu)closeNav();else if(e.target.closest('a'))finishNav()};
compact.addEventListener('change',finishNav);window.addEventListener('pageshow',finishNav);
all('.tabs button').forEach(b=>b.onclick=()=>{all('.tabs button').forEach(x=>x.setAttribute('aria-pressed',x===b));$('#shot').srcset=`/static/small-show-${b.dataset.img}.webp 640w,/static/show-${b.dataset.img}.webp 1260w`;$('#shot').src='/static/show-'+b.dataset.img+'.webp';$('#shot').alt=b.textContent;$('#explain').textContent=b.dataset.desc;$('#more').href=b.dataset.url;if($('#tryPanel'))$('#tryPanel').href='/demo/'+({desk:'',form:'check/new',book:'?page=ledger',reports:'?page=reports',alerts:'alerts',exchanges:'exchanges',secure:'security',people:'?page=people'}[b.dataset.img]||'')});
if($('#zoom')){$('#enlarge').onclick=()=>{$('#zoom img').alt=$('#shot').alt;$('#zoom img').src=$('#shot').src;$('#zoom').showModal()};$('[data-close]').onclick=()=>$('#zoom').close()}
const find=$('[data-find]');let category='';const normalize=s=>s.replace(/[ي]/g,'ی').replace(/ك/g,'ک').replace(/[\s‌]/g,'').toLowerCase();
const targets=find?all(find.dataset.find).map(a=>[a,normalize(a.textContent)]):[];function filter(){let count=0;const term=normalize(find.value);targets.forEach(([a,text])=>{a.hidden=!!(category&&category!==a.dataset.cat)||!text.includes(term);if(!a.hidden)count++});$('#found').textContent=count.toLocaleString('fa-IR')+' نتیجه';$('#empty').hidden=!!count}
if(find){find.oninput=filter;$('#clearSearch').onclick=()=>{find.value='';const first=$('[data-filter]');if(first)first.click();else filter();find.focus()};window.addEventListener('pageshow',filter)}all('[data-filter]').forEach(b=>b.onclick=()=>{category=b.dataset.filter;all('[data-filter]').forEach(x=>x.setAttribute('aria-pressed',x===b));filter()});
if(document.body.dataset.page&&navigator.doNotTrack!=='1'&&!navigator.globalPrivacyControl){
let ref='';try{ref=new URL(document.referrer).hostname}catch{}
const raw=(new URLSearchParams(location.search).get('utm_source')||ref).toLowerCase().trim();
const sources=[['Gemini','gemini.google.com','gemini'],['ChatGPT','chatgpt.com','chat.openai.com','chatgpt'],['Perplexity','perplexity.ai','perplexity'],['Claude','claude.ai','claude'],['Copilot','copilot.microsoft.com','copilot'],['بینگ','bing.com','bing'],['گوگل','google.com','google','google.co.uk','google.de','google.ca'],['تلگرام','t.me','telegram.org','telegram'],['اینستاگرام','instagram.com','instagram']];
const source=sources.find(([_,...hosts])=>hosts.some(h=>raw===h||(h.includes('.')&&raw.endsWith('.'+h))))?.[0]||'';
fetch('/pulse',{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json','X-Tisa-Public':'1'},body:JSON.stringify({page:document.body.dataset.page,source}),keepalive:true}).catch(()=>{});}
if($('.share40')){
 const row=$('.share40'),url=$('link[rel=canonical]').href,msg=row.querySelector('span');row.hidden=false;
 const copy=async()=>{try{await navigator.clipboard.writeText(url);msg.textContent='پیوند کپی شد'}catch{msg.textContent=url}};
 $('#copy40').onclick=copy;$('#send40').hidden=!navigator.share;
 $('#send40').onclick=async()=>{try{await navigator.share({title:document.title,url})}catch(e){if(e.name!=='AbortError')await copy()}};
}
const drops=all('.drop315 button');
function toggleGroup(active){for(const b of drops){b.setAttribute('aria-expanded',String(active===b));b.nextElementSibling.hidden=b!==active}}
for(const b of drops){
 b.onclick=()=>toggleGroup(b.nextElementSibling.hidden?b:null);
 b.onkeydown=e=>{if(e.key==='ArrowDown'){e.preventDefault();toggleGroup(b);b.nextElementSibling.querySelector('a').focus()}};
}
for(const type of ['click','focusin'])document.addEventListener(type,e=>{if(!e.target.closest('.drop315'))toggleGroup(null);else if(type==='focusin'&&drops.includes(e.target)&&e.target.nextElementSibling.hidden)toggleGroup(null)});
document.addEventListener('keydown',e=>{if(e.key==='Escape'){const b=drops.find(x=>!x.nextElementSibling.hidden);if(b){toggleGroup(null);b.focus()}}});
compact.addEventListener('change',()=>toggleGroup(null));window.addEventListener('pageshow',()=>toggleGroup(null));
function openLesson(){if(/^#lesson-\d+$/.test(location.hash)){const el=document.getElementById(location.hash.slice(1));if(el){if(el.hidden)$('#clearSearch').click();el.open=true;el.scrollIntoView()}}}
window.addEventListener('hashchange',openLesson);window.addEventListener('pageshow',openLesson);
