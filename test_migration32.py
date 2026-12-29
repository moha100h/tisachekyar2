"""Usage: python test_migration32.py ../TISA-CHECKYAR-3.0.1.zip (trusted previous release only)."""
from pathlib import Path
from zipfile import ZipFile
from tempfile import TemporaryDirectory
import os,sys,subprocess,secrets
old=Path(sys.argv[1]);new=Path(__file__).parent.resolve()
with TemporaryDirectory() as d:
 root=Path(d);folder=root/'old';folder.mkdir()
 with ZipFile(old) as z:
    for path in ['core.py','templates/bill.html','templates/holidays.json']:
        f=folder/path;f.parent.mkdir(exist_ok=True);f.write_bytes(z.read('tisa/'+path))
 env=dict(os.environ,TISA_SECRET=secrets.token_hex(32),TISA_DATA=str(root/'data'),PYTHONDONTWRITEBYTECODE='1')
 def run(folder,code):subprocess.run([sys.executable,'-c',code],cwd=folder,env=env,check=True)
 start="from core import *\nuid='b'*32\n"
 run(folder,start+'''
with db() as con:con.execute('insert into users(id,email,chat) values(?,?,?)',(uid,'example@example.org',850))
pic=io.BytesIO();Image.new('RGB',(80,20),'black').save(pic,'PNG')
f=dict(kind=kinds[0],owner='خودم',medium='کاغذی',status=statuses[0],num='003',person='قبلی',issued=today(),due=today(),amount='987654321012345678',a0=1)
a=save(uid,f,image=pic.getvalue());b=save(uid,dict(f,num='004'));assert to_trash(uid,b,get(uid,b)['rev']);backup(uid)
''')
 run(new,start+'''
assert user(uid)['chat']==850
old=archives(uid)[0]
for i in range(2):
 r=rows(uid,{})[0];assert r['amount']==987654321012345678 and r['num']=='003' and r['alerts']=='0'
 with db(uid) as c:
    assert one(c,'select count(*) from trash')[0]==1
    assert digest(one(c,'select original from pics')[0])==r['pic']
    assert not one(c,'pragma foreign_key_check')
 if i==0:restore(uid,old,protect=True)
print('PASS 3.0.1 account, connected chat, amount, image, trash, reminder, ZIP migration to 3.0.2')
''')
