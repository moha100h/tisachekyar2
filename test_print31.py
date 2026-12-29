from test_system import c,seed
from itertools import product
import base64,io
from pypdf import PdfReader

def check(size,layout,design,signature,n=19,receipt=None):
    buf=io.BytesIO();c.Image.new('RGB',(100,48),'gold').save(buf,'PNG')
    brand=dict(size=size,layout=layout,design=design,signature=signature,logo=base64.b64encode(buf.getvalue()).decode(),company='گروه آزمایشی',address='تهران خیابان بهار '*8,manager='مدیر آزمون',tel='02122222222',national='123456',footer='متن پایانی گزارش جهت بررسی و تطبیق اسناد مالی '*6)
    rs=[dict(seed(i),num=str(800000+i),amount=999999999999999999-i,recipient='',note='') for i in range(n)]
    rs[2].update(person='گروه صنعتی آفتاب '*5,project='طرح توسعه '*10,recipient='مهندسی '*14,status=c.statuses[-1]);rs[3]['person']='توسعه '*14
    doc=c.invoice_document(rs,brand,receipt)
    raw=doc.write_pdf();assert len(PdfReader(io.BytesIO(raw)).pages)==len(doc.pages)>1
    keys=[];fixed=[]
    for page in doc.pages:
        items=list(page._page_box.descendants())
        items.extend(y for x in list(items) if hasattr(x,"_box") for y in list(x._box.descendants())[1:])
        def band(k):return next(b for b in items if b.element_tag==k)
        h,f=band('header'),band('footer');t=band('thead');rows=[b for b in items if b.element_tag=='tr' and b.element.get('data-row')];assert rows
        keys.extend(int(b.element.get('data-row')) for b in rows)
        assert h.position_y+h.margin_height()<t.position_y and rows[-1].position_y+rows[-1].margin_height()<f.position_y,(layout,size,keys)
        signs=[b.position_y for b in items if b.element_tag=='div' and b.element.get('class')=='sign'];assert bool(signs)==signature
        fixed.append((round(h.position_y),round(f.position_y),[round(y) for y in signs]))
        text=''.join(getattr(b,'text','') for b in items);assert c.money(sum(r['amount'] for r in rs)) in text and 'متن پایانی' in text and 'گروه آزمایشی' in text
    assert keys==list(range(1,n+1)) and all(x==fixed[0] for x in fixed), (keys,fixed)
    print('PASS',size,layout,design,signature,n,len(doc.pages),flush=True)
    if layout=='portrait' and size=='A5' and signature and design=='formal':open('../stress31.pdf','wb').write(raw)
if __name__=='__main__':
    for args in product(['A5','A4'],['portrait','landscape'],['formal','eco','minimal'],[True,False]):check(*args)
    check('A4','landscape','formal',True,100)
    check('A5','landscape','minimal',True,12,dict(num='101',amount=100,person='تست',due=c.today(),ts=c.stamp(),reason='تعویض چک'))
