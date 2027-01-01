const q=s=>document.querySelector(s);if(q('#back'))q('#back').onclick=()=>history.back();if(q('#pic')){const show=()=>{q('.searchpreview h3').textContent=q('[name=seo]').value;q('.searchpreview p').textContent=q('[name=desc]').value;q('#picview').src=q('#pic').selectedOptions[0].dataset.src};q('#compose').oninput=show;show()}
document.querySelectorAll('[data-confirm]').forEach(f=>f.onsubmit=()=>confirm(f.dataset.confirm));
const toggle=q('#toggle321'),rail=q('.rail');
if(toggle){toggle.hidden=false;const setMenu=on=>{rail.classList.toggle('expanded',on);toggle.setAttribute('aria-expanded',on)};toggle.onclick=()=>setMenu(!rail.classList.contains('expanded'));document.addEventListener('keydown',e=>{if(e.key==='Escape')setMenu(false)});document.addEventListener('click',e=>{if(!rail.contains(e.target))setMenu(false)})}
if(q('#lookup')){
 const items=[...document.querySelectorAll('.registry .item')],phase=q('#phase'),pager=q('#pager'),fa=n=>n.toLocaleString('fa-IR'),norm=s=>s.toLowerCase().replace(/ي/g,'ی').replace(/ك/g,'ک').replace(/[\s\u200c]/g,'');
 function filter(page=0){const visible=items.filter(i=>norm(i.textContent).includes(norm(q('#lookup').value))&&(!phase?.value||i.dataset.phase===phase.value));items.forEach(i=>i.hidden=true);visible.slice(page*10,page*10+10).forEach(i=>i.hidden=false);pager.replaceChildren();const n=visible.length;let t=document.createElement('span');t.role='status';t.textContent=n?`${fa(page*10+1)} تا ${fa(Math.min(n,page*10+10))} از ${fa(n)}`:'موردی پیدا نشد.';pager.append(t);if(n>10)for(const [label,p] of [['قبلی',page-1],['بعدی',page+1]]){let b=document.createElement('button');b.textContent=label;b.disabled=p<0||p*10>=n;b.onclick=()=>{filter(p);q('#lookup').scrollIntoView({block:'center'})};pager.append(b)}}
 q('#lookup').oninput=()=>filter();if(phase)phase.onchange=()=>filter();filter();
}
if(q('#seoSwitch')){
 const tabs=[...document.querySelectorAll('[data-open]')];q('#seoSwitch').hidden=false;
 const showTab=()=>{let key=tabs.find(t=>t.dataset.open===location.hash.slice(1))?.dataset.open||'performance';tabs.forEach(t=>t.setAttribute('aria-pressed',t.dataset.open===key));document.querySelectorAll('[data-panel]').forEach(el=>el.hidden=el.dataset.panel!==key);if(key==='suggest')q('#suggest').open=true};
 tabs.forEach(t=>t.onclick=()=>{history.replaceState(null,'','#'+t.dataset.open);showTab()});addEventListener('hashchange',showTab);showTab();
}
if(q('#compose')){let dirty=false;const form=q('#compose');form.addEventListener('input',()=>dirty=true);form.addEventListener('submit',()=>dirty=false);window.addEventListener('beforeunload',e=>{if(dirty){e.preventDefault();e.returnValue=''}});for(const field of form.querySelectorAll('[name=seo],textarea[name=desc]')){const read=document.createElement('small');field.after(read);const update=()=>read.textContent=field.value.length.toLocaleString('fa-IR')+' نویسه';field.addEventListener('input',update);update()}}
;const copier420=q('#copy420');if(copier420)copier420.onclick=async()=>{try{await navigator.clipboard.writeText(q('#callback420').textContent);copier420.textContent='نشانی کپی شد'}catch{copier420.textContent='متن بالا را دستی کپی کنید'}};
