(()=>{
 const find=id=>document.getElementById(id),key='tisa.toolPins',cards=[...document.querySelectorAll('.entry')],buttons=[...document.querySelectorAll('#kinds button')];let category='0',pins=new Set();
 try{pins=new Set(JSON.parse(localStorage.getItem(key)||'[]'))}catch{}
 const norm=s=>s.replace(/ي/g,'ی').replace(/ك/g,'ک').replace(/[أآ]/g,'ا').replace(/[\s\u200c]/g,'');
 function draw(){let n=0;for(const card of cards){const saved=pins.has(card.dataset.slug),b=card.querySelector('button');b.hidden=false;b.setAttribute('aria-pressed',saved);b.title=saved?'حذف نشان':'نشان کردن روی این دستگاه';card.hidden=!(category==='0'||(category==='4'?saved:category===card.dataset.type))||!norm(card.textContent).includes(norm(find('seek').value));if(!card.hidden)n++}
 buttons.forEach(b=>b.setAttribute('aria-pressed',category===b.dataset.cat));find('absent').hidden=!!n;find('absent').firstElementChild.textContent=category==='4'&&!pins.size?'برای دسترسی سریع، نشان کنار نام ابزار را بزنید.':'ابزاری پیدا نشد. عبارت کوتاه‌تری امتحان کنید.'}
 buttons.forEach(b=>b.onclick=()=>{category=b.dataset.cat;draw()});find('seek').oninput=draw;find('absent').querySelector('button').onclick=()=>{find('seek').value='';buttons[0].click()};
 cards.forEach(c=>c.querySelector('button').onclick=()=>{let id=c.dataset.slug;if(pins.has(id))pins.delete(id);else pins.add(id);try{localStorage.setItem(key,JSON.stringify([...pins]))}catch{find('storeMessage').textContent='نشان‌ها فقط تا بستن این صفحه می‌مانند.'}draw()});find('finder').hidden=false;draw();
})();
