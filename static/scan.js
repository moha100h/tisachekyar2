(()=>{
const pending=new WeakMap(),attached=new WeakMap(),fills=new WeakMap();
function clearScan(f){
 const box=f.querySelector('.scan41');if(!box)return;
 const pic=box.querySelector('img');if(pic.src)URL.revokeObjectURL(pic.src);pic.hidden=true;pic.removeAttribute('src');
 box.querySelector('output').replaceChildren();
 for(const [el,v] of fills.get(f)||[])if(el.value===v){el.value='';el.dispatchEvent(new Event('input',{bubbles:true}))}
 fills.delete(f);
 if(attached.delete(f)){const pre=f.querySelector('#preview');URL.revokeObjectURL(pre.src);pre.hidden=true;pre.removeAttribute('src');f.elements.image.nextElementSibling.textContent='فایلی انتخاب نشده'}
}
window.scanPayload411=(f,data)=>{if(f.dataset.scanning)throw Error('تا پایان اسکن صبر کنید.');if(attached.has(f))data.set('image',attached.get(f))};
async function prepare(file){
 if(!file.size)throw Error('فایل خالی است؛ دوباره عکس را انتخاب کنید.');
 if(file.size>32*1024**2)throw Error('حجم عکس بیش از ۳۲ مگابایت است. حاشیه‌های آن را برش دهید.');
 const url=URL.createObjectURL(file),im=new Image();
 try{
 const head=new Uint8Array(await file.slice(0,16).arrayBuffer());
 const jpeg=head[0]===255&&head[1]===216,png=head[0]===137&&head[1]===80,webp=String.fromCharCode(...head.slice(8,12))==='WEBP',heif=String.fromCharCode(...head.slice(4,8))==='ftyp';
 if(!jpeg&&!png&&!webp&&!heif)throw Error('نوع فایل پشتیبانی نمی‌شود؛ عکس JPEG یا PNG انتخاب کنید.');
 await new Promise((ok,no)=>{im.onload=ok;im.onerror=()=>no(Error(heif?'این مرورگر عکس HEIC را نمی‌خواند؛ عکس را به JPEG تبدیل کنید.':'تصویر باز نشد. نسخهٔ سالم عکس را از گالری انتخاب کنید.'));im.src=url});
 const w=im.naturalWidth,h=im.naturalHeight,edge=Math.max(w,h);
 if(!w||!h||w*h>52000000||edge>16000)throw Error('ابعاد عکس خارج از محدوده است؛ فقط محدودهٔ چک را برش بزنید.');
 if(!heif&&file.size<=12582912&&w*h<=24000000&&edge<=4100)return file;
 const c=document.createElement('canvas'),scale=Math.min(1,3000/edge);c.width=Math.round(w*scale);c.height=Math.round(h*scale);
 try{
 const ctx=c.getContext('2d');if(!ctx)throw Error();ctx.fillStyle='white';ctx.fillRect(0,0,c.width,c.height);ctx.imageSmoothingQuality='high';ctx.drawImage(im,0,0,c.width,c.height);
 const blob=await new Promise(ok=>c.toBlob(ok,'image/jpeg',.94));if(!blob||blob.size>12582912)throw Error();return new File([blob],'scan.jpg',{type:'image/jpeg'});
 }catch{throw Error('کوچک‌سازی عکس انجام نشد؛ عکس را برش دهید و دوباره انتخاب کنید.')}finally{c.width=c.height=1}
 }finally{URL.revokeObjectURL(url)}
}
function element(tag,cls='',text=''){
 const n=document.createElement(tag);n.className=cls;n.textContent=text;if(tag==='button')n.type='button';return n;
}
function review(f,x,pre,out){
 const marks=new Map();fills.set(f,marks);
 const check=element('input');check.type='checkbox';check.required=true;
 const title=element('strong','readTitle',`${Object.keys(x.values).length.toLocaleString('fa-IR')} مورد از ۵ مورد خوانده شد`);
 const status=element('div','ocrHint',x.warning);
 const list=element('div','readList');const rows={};
 const tool=element('button','light scanEdit','اصلاح کادر و خواندن دوباره');
 const note=element('small','','تیک سبز یعنی مقدار در فرم قرار گرفته است. سایر پیشنهادها را پس از بررسی لمس کنید.');
 const label=element('label','scanAck');label.append(check,' مبلغ ریالی، شناسه، تاریخ و تصویر را با اصل چک مقایسه کردم.');
 const editor=element('div','scanEditor');editor.hidden=true;
 out.replaceChildren(title,status,list,note,tool,editor,label);
 if(pending.get(f)?.length)title.append(' · '+pending.get(f).length.toLocaleString('fa-IR')+' در صف');
 const keys=['amount','sayad','num','due','bank'];
 keys.forEach(k=>{const el=f.elements[k];if(el.dataset.scanWatch)return;el.dataset.scanWatch='1';el.addEventListener('input',()=>{const ack=f.querySelector('.scanAck input');if(ack)ack.checked=false;const row=f.querySelector('.reading[data-key='+k+']');if(row)row.classList.remove('placed')})});
 function offer(k,result,auto){
   const el=f.elements[k],v=result.values[k],b=element('button','reading');
   const name=element('span','',x.labels[k]),val=element('b','',!v?'انتخاب محدوده':k==='amount'?v.replace(/\B(?=(\d{3})+(?!\d))/g,','):v);
   const quality=element('small','',v?(result.votes[k]>1?'چند خوانش':'تک‌خوانش'):'خوانده نشد');
   b.dataset.key=k;b.append(name,val,quality);if(rows[k])rows[k].replaceWith(b);else list.append(b);rows[k]=b;
   if(!v){b.classList.add('missing');b.onclick=()=>open(k);return}
   const apply=()=>{el.value=v;el.dispatchEvent(new Event('input',{bubbles:true}));el.dispatchEvent(new Event('change',{bubbles:true}));marks.set(el,el.value);b.classList.add('placed');check.checked=false};
   b.onclick=()=>{if(el.value&&el.value!==v&&!b.classList.contains('placed')&&!confirm('مقدار واردشده با پیشنهاد جدید جایگزین شود؟'))return;apply()};
   if(auto&&!el.value&&(result.votes[k]>1||(['num','bank'].includes(k)&&result.scores[k]>=65)))apply();
 }
 keys.forEach(k=>offer(k,x,true));
 const select=element('select');select.setAttribute('aria-label','نوع محدوده');select.append(new Option('کل چک',''));keys.forEach(k=>select.append(new Option(x.labels[k],k)));
 const canvas=element('canvas');canvas.setAttribute('aria-label','با کشیدن روی عکس محدودهٔ نوشته را مشخص کنید');
 const rotate=element('button','light','چرخش ۹۰°'),reset=element('button','light','تمام عکس'),go=element('button','gold','خواندن محدوده'),cancel=element('button','light','بستن');
 const feedback=element('div','ocrHint');feedback.setAttribute('role','status');
 editor.append(element('small','','نوع نوشته را انتخاب کنید و روی عکس فقط دور همان نوشته کادر بکشید. عکس پیوست تغییر نمی‌کند.'),select,canvas,rotate,reset,go,cancel,feedback);
 let angle=0,area=null,origin=null;
 function paint(target=canvas){
   const w=pre.naturalWidth,h=pre.naturalHeight;if(!w)return;
   const scale=target===canvas?Math.min(1,1100/Math.max(w,h)):1;
   target.width=Math.round((angle%2?h:w)*scale);target.height=Math.round((angle%2?w:h)*scale);
   const c=target.getContext('2d');c.save();c.fillStyle='#fff';c.fillRect(0,0,target.width,target.height);c.translate(target.width/2,target.height/2);c.rotate(angle*Math.PI/2);c.drawImage(pre,-w*scale/2,-h*scale/2,w*scale,h*scale);c.restore();
   if(target===canvas&&area){c.beginPath();c.rect(0,0,canvas.width,canvas.height);c.rect(...area);c.fillStyle='#10131c99';c.fill('evenodd');c.strokeStyle='#c7952f';c.lineWidth=4;c.strokeRect(...area)}
 }
 function open(k){if(f.dataset.scanning)return;select.value=k;editor.hidden=false;tool.hidden=true;feedback.textContent='';area=null;paint();editor.scrollIntoView({block:'nearest'})}
 tool.onclick=()=>open('');cancel.onclick=()=>{editor.hidden=true;tool.hidden=false;canvas.width=1};
 pre.addEventListener('load',()=>{if(editor.isConnected&&!editor.hidden)paint()},{once:true});
 rotate.onclick=()=>{angle=(angle+1)%4;area=null;paint()};reset.onclick=()=>{area=null;paint()};
 function point(e){const r=canvas.getBoundingClientRect();return [Math.min(1,Math.max(0,(e.clientX-r.left)/r.width))*canvas.width,Math.min(1,Math.max(0,(e.clientY-r.top)/r.height))*canvas.height]}
 canvas.onpointerdown=e=>{if(!e.isPrimary||f.dataset.scanning)return;canvas.setPointerCapture(e.pointerId);origin=point(e)};
 canvas.onpointermove=e=>{if(!origin||!e.isPrimary)return;const [x,y]=point(e),[a,b]=origin;area=[Math.min(a,x),Math.min(b,y),Math.abs(x-a),Math.abs(y-b)];paint()};
 canvas.onpointerup=canvas.onpointercancel=()=>{origin=null};
 go.onclick=async()=>{
   if(f.dataset.scanning)return;
   if(select.value&&!area){feedback.textContent='ابتدا روی عکس دور نوشتهٔ موردنظر کادر بکشید.';return}
   if(area&&(area[2]<12||area[3]<8)){feedback.textContent='کادر را کمی بزرگ‌تر بکشید.';return}
   const buttons=[...f.querySelectorAll('.scan41 button,.scan41 select,.scan41 input,footer button,[name=image]')].filter(el=>!el.disabled);buttons.forEach(b=>b.disabled=true);f.dataset.scanning='1';check.checked=false;
   const ctl=new AbortController(),timeout=setTimeout(()=>ctl.abort(),40000);feedback.replaceChildren('خواندن محدوده…',element('progress'));
   try{
    const full=element('canvas');paint(full);const [a,b,w,h]=area||[0,0,canvas.width,canvas.height],sx=full.width/canvas.width,sy=full.height/canvas.height;
    const cut=element('canvas');cut.width=Math.round(w*sx);cut.height=Math.round(h*sy);cut.getContext('2d').drawImage(full,a*sx,b*sy,w*sx,h*sy,0,0,cut.width,cut.height);full.width=1;
    const blob=await new Promise(ok=>cut.toBlob(ok,'image/jpeg',.97));cut.width=1;if(!blob)throw Error('کادر را کوچک‌تر انتخاب کنید.');
    const form=new FormData();form.append('image',blob,'crop.jpg');form.append('manual','1');form.append('field',select.value);form.append('csrf',f.elements.csrf.value);
    const res=await fetch('/scan',{method:'POST',body:form,headers:{'X-Tisa':'1'},signal:ctl.signal});const r=await res.json().catch(()=>({}));if(!res.ok||!r.values)throw Error(r.error||'خواندن محدوده انجام نشد. دوباره تلاش کنید.');
    const keys=Object.keys(r.values);if(!keys.length){feedback.textContent=r.warning||'خوانده نشد؛ کادر را تغییر دهید.';return}
    keys.forEach(k=>offer(k,r,false));title.textContent='نتیجهٔ بازخوانی · برای درج لمس کنید';status.textContent='پیشنهاد تازه برای '+keys.map(k=>x.labels[k]).join('، ')+'؛ تا زمان لمس ردیف، فرم تغییر نمی‌کند. '+r.warning;cancel.onclick();list.scrollIntoView({block:'nearest'});
   }catch(e){feedback.textContent=e.name==='AbortError'?'پاسخ اسکن نرسید؛ دوباره تلاش کنید.':e.message}
   finally{clearTimeout(timeout);delete f.dataset.scanning;buttons.forEach(b=>b.disabled=false)}
 };
}

async function read(f,file){
 const box=f.querySelector('.scan41'),out=box.querySelector('output'),pic=box.querySelector('img'),submit=f.querySelector('footer button');
 if(!file||submit.disabled||f.dataset.scanning)return;
 clearScan(f);f.dataset.scanning='1';box.setAttribute('aria-busy','true');
 const buttons=[...box.querySelectorAll('input[type=file]'),submit,f.elements.image];buttons.forEach(x=>x.disabled=true);
 const progress=document.createElement('progress'),msg=document.createElement('span');progress.setAttribute('aria-label','پیشرفت اسکن');msg.textContent='آماده‌سازی عکس…';out.append(msg,progress);
 const signal=new AbortController();let timer;
 try{
 await new Promise(r=>setTimeout(r,45));const ready=await prepare(file);if(!f.isConnected)return;
 const data=new FormData();data.append('csrf',f.elements.csrf.value);data.append('image',ready);
 msg.textContent='اصلاح تصویر و خواندن چندمرحله‌ای چک…';timer=setTimeout(()=>signal.abort(),50000);
 const res=await fetch('/scan',{method:'POST',body:data,signal:signal.signal,headers:{'X-Tisa':'1'}});
 if(res.redirected||res.status===401)throw Error('نشست شما پایان یافته؛ دوباره وارد شوید.');
 if(res.status===413)throw Error('حجم تصویر از حد مجاز سرور بیشتر است.');
 const x=await res.json().catch(()=>({}));if(!res.ok||!x.values)throw Error(x.error||'پاسخ اسکن معتبر نیست؛ وضعیت سرور را بررسی کنید.');
 if(!f.isConnected)return;
 f.elements.image.value='';attached.set(f,ready);f.elements.image.nextElementSibling.textContent=file.name;
 const pre=f.querySelector('#preview');pre.src=URL.createObjectURL(ready);pre.hidden=false;
 pic.src=URL.createObjectURL(new Blob([Uint8Array.from(atob(x.preview),c=>c.charCodeAt(0))],{type:'image/webp'}));pic.hidden=false;
 review(f,x,pre,out);
 }catch(e){clearScan(f);out.textContent=e.name==='AbortError'?'پاسخ اسکن نرسید؛ اتصال را بررسی کنید.':e instanceof TypeError?'ارتباط با سرور برقرار نشد.':e.message;const retry=document.createElement('button');retry.type='button';retry.className='light';retry.textContent='تلاش دوباره';retry.onclick=()=>read(f,file);out.append(retry)}
 finally{clearTimeout(timer);delete f.dataset.scanning;box.removeAttribute('aria-busy');buttons.forEach(x=>x.disabled=false)}
}
document.addEventListener('change',e=>{const el=e.target;if(el.type!=='file')return;const f=el.form;if(!f?.querySelector('.scan41'))return;
 if(el.name==='image'&&el.files.length){clearScan(f);pending.delete(f);return}
 if(!el.closest('.scan41'))return;const a=Array.from(el.files);el.value='';if(a.length>12){alert('حداکثر ۱۲ تصویر در هر نوبت');return}if(!a.length)return;const first=a.shift();pending.set(f,a);read(f,first)},true);
window.next41=f=>{const q=pending.get(f);if(!q?.length)return false;clearScan(f);const id=f.elements.submission;f.reset();f.querySelectorAll("input[type=file]").forEach(x=>{if(x.nextElementSibling)x.nextElementSibling.textContent="فایلی انتخاب نشده"});f.querySelector("#preview").hidden=true;id.value=crypto.getRandomValues(new Uint8Array(16)).reduce((s,x)=>s+x.toString(16).padStart(2,'0'),'');f.elements.status.dispatchEvent(new Event('change',{bubbles:true}));f.querySelector(".scan41").scrollIntoView();queueMicrotask(()=>read(f,q.shift()));return true};
})();
