import os,sys,tempfile,time,statistics,secrets
with tempfile.TemporaryDirectory() as tmp:
 os.environ.update(TISA_SECRET=secrets.token_hex(32),TISA_DATA=tmp,BASE_URL='',SMTP_HOST='',BOT_TOKEN='')
 sys.path.insert(0,sys.argv[1] if len(sys.argv)>1 else '.')
 import core as c,app
 u=c.ident();a=app.app.test_client();day=c.today()
 with c.db() as con:
  con.execute('insert into users(id,email) values(?,?)',(u,'bench@example.org'))
  con.execute('insert into sessions values(?,?,?,?,?)',('bench',u,'bench',int(time.time()),0))
 with a.session_transaction() as s:s.update(uid=u,v=0,csrf='bench',sid='bench')
 with c.db(u) as con:
  con.executemany('insert into checks(id,num,person,project,kind,amount,status,due,issued,phone,sayad,recipient) values(?,?,?,?,?,?,?,?,?,?,?,?)',[(f'{i:032x}',str(i),'کاربر '+str(i%50),'بهار',c.kinds[i%2],950000,c.statuses[0],day,day,'','','') for i in range(10000)])
 for url in ['/','/?page=ledger','/?q=9498','/?page=projects','/?page=people']:
  vals=[]
  for _ in range(21):
   start=time.process_time();r=a.get(url);assert r.status_code==200,(url,r.status_code);assert url!='/?q=9498' or r.data.count(b'tr data-id=')==1; vals.append((time.process_time()-start)*1000)
  print(url,round(statistics.mean(vals[1:]),2),'ms CPU',len(r.data),'bytes',flush=True)
