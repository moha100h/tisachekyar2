(()=>{
const pending=new WeakMap();
async function read(f,file){
 const box=f.querySelector('.scan41'),out=box.querySelector('output'),pic=box.querySelector('img'),buttons=box.querySelectorAll('input,button'),submit=f.querySelector('footer button');
 if(!file||submit.disabled)return;
 out.replaceChildren();pic.hidden=true;
 if(file.size>12582912){out.textContent='هر عکس باید کمتر از ۱۲ مگابایت باشد.';return}
 const data=new FormData();data.append('csrf',f.elements.csrf.value);data.append('image',file);
 const dt=new DataTransfer();dt.items.add(file);f.elements.image.files=dt.files;f.elements.image.dispatchEvent(new Event('change',{bubbles:true}));
 f.elements.image.disabled=submit.disabled=true;buttons.forEach(x=>x.disabled=true);out.textContent='در حال خواندن تصویر…';
 try{
 const res=await fetch('/scan',{method:'POST',body:data,headers:{'X-Tisa':'1'}}),x=await res.json();if(!res.ok)throw Error(x.error);
 if(!f.isConnected)return;
 if(pic.src)URL.revokeObjectURL(pic.src);pic.src=URL.createObjectURL(new Blob([Uint8Array.from(atob(x.preview),c=>c.charCodeAt(0))],{type:'image/webp'}));pic.hidden=false;
 out.textContent=x.warning+' '+(pending.get(f)?.length?'در صف: '+pending.get(f).length:'');
 for(const [k,v] of Object.entries(x.values)){
  const b=document.createElement('button');b.type='button';b.className='light';b.textContent=x.labels[k]+' · '+v+' ('+x.scores[k]+'٪)';b.onclick=()=>{const el=f.elements[k];el.value=v;el.dispatchEvent(new Event('input',{bubbles:true}));el.dispatchEvent(new Event('change',{bubbles:true}));b.textContent='✓ '+x.labels[k]+' · '+v};out.append(b);if(!f.elements[k].value)b.click();
 }
 const label=document.createElement('label'),check=document.createElement('input');check.type='checkbox';check.required=true;label.append(check,' تصویر، مبلغ ریالی، شناسه و تاریخ‌ها را بررسی کردم.');out.append(label);
 }catch(e){out.textContent=e.message||'اسکن انجام نشد؛ فرم را دستی کامل کنید.'}
 finally{f.elements.image.disabled=submit.disabled=false;buttons.forEach(x=>x.disabled=false)}
}
document.addEventListener('change',e=>{if(!e.target.matches('.scan41 input[type=file]'))return;const f=e.target.form,a=Array.from(e.target.files);if(a.some(x=>x.size>12582912)){e.target.value="";alert("هر تصویر باید حداکثر ۱۲ مگابایت باشد.");return}if(a.length>12){alert('حداکثر ۱۲ تصویر در هر نوبت');return}if(!a.length)return;const first=a.shift();pending.set(f,a);e.target.value='';read(f,first)});
window.next41=f=>{const q=pending.get(f);if(!q?.length)return false;const id=f.elements.submission;f.reset();f.querySelectorAll("input[type=file]").forEach(x=>{if(x.nextElementSibling)x.nextElementSibling.textContent="فایلی انتخاب نشده"});f.querySelector("#preview").hidden=true;id.value=crypto.getRandomValues(new Uint8Array(16)).reduce((s,x)=>s+x.toString(16).padStart(2,'0'),'');f.elements.status.dispatchEvent(new Event('change',{bubbles:true}));f.querySelector(".scan41").scrollIntoView();queueMicrotask(()=>read(f,q.shift()));return true};
})();
