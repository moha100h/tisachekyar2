import sys,os,time,tempfile,statistics
os.environ.update(TISA_SECRET='local-only',TISA_DATA=tempfile.mkdtemp(),BASE_URL='')
sys.path.insert(0,sys.argv[1]);import core as c, app
u=c.ident();a=app.app.test_client()
with c.db() as con: con.execute('insert into users(id,email) values(?,?)',(u,'bench@example.org'))
with a.session_transaction() as s:s.update(uid=u,v=0,csrf='bench')
with c.db(u) as con:
 con.executemany('insert into checks(id,num,person,project,kind,amount,status,due,issued,phone,sayad,recipient) values(?,?,?,?,?,?,?,?,?,?,?,?)',[(str(i),str(i),'کاربر '+str(i),'بهار',c.kinds[i%2],950000,c.statuses[0],c.today(),c.today(),'','','') for i in range(1500)])
for url in ['/','/?page=ledger','/?q=1498']:
 vals=[]
 for _ in range(6):
  start=time.process_time();r=a.get(url);assert r.status_code==200;assert url!="/?q=1498" or r.data.count(b"tr data-id=")==1; vals.append((time.process_time()-start)*1000)
 print(url,round(statistics.median(vals[1:]),2),'ms',len(r.data),'bytes',flush=True)
