"""Non-root integration: real tar, SQLite, stage, switch, simulated units and HTTPS."""
import os, tempfile, subprocess, tarfile, shutil, sqlite3, sys, hashlib
from pathlib import Path
os.chdir(Path(__file__).resolve().parent)
assert os.geteuid()!=0
subprocess.run(['bash','update.sh','--check'],check=True)
for mode in ('normal','bad-assets','bad-key','no-bot','legacy'):
 with tempfile.TemporaryDirectory() as td:
    root=Path(td)
    a=root/'opt/tisa';d=root/'var/lib/tisa';e=root/'etc/tisa';u=root/'etc/systemd/system';n=root/'etc/nginx/sites-available'
    for folder in [a/'venv/bin',d,e,u,n]: folder.mkdir(parents=True)
    (a/'venv/bin/python').symlink_to(sys.executable)
    for f in ('core.py','app.py'): (a/f).write_text('# old')
    shutil.copy('requirements.txt',a)
    if mode=='legacy':
        (a/'requirements.txt').write_text(Path('requirements.txt').read_text().split('pyzipper==')[0])
    (e/'key').write_text('key' if mode!='bad-key' else 'other')
    (e/'tisa.env').write_text(f'TISA_SECRET="key"\nTISA_DATA="{d}"\nBASE_URL="https://example.org"\n')
    (n/'tisa').write_text('nginx')
    for unit in ('tisa.service','tisa@.service'): (u/unit).write_text('unit')
    for f in ('accounts.db','ledger.db'):
        with sqlite3.connect(d/f) as c:
            c.execute('create table records(item blob)');c.execute('insert into records values(?)',(os.urandom(32000),))
        c.close()
    (d/'backup.zip').write_bytes(os.urandom(24000))
    def fingerprint(): return {p:hashlib.sha256(p.read_bytes()).digest() for directory in (d,e) for p in directory.iterdir()}
    before=fingerprint()
    sh=Path('deploy/upgrade.sh').read_text()
    for folder in ['/etc','/var','/opt']: sh=sh.replace('='+folder,'='+td+folder)
    sh=sh.replace(' -C / ',' -C / ').replace(' etc/systemd/system/',f' {td[1:]}/etc/systemd/system/').replace('runuser -u tisa -- ','')
    if mode=='legacy':
        sh=sh.replace('"$next/venv/bin/python" -m pip install','echo mock-install > "$ROOT/deps"; true').replace('"$next/venv/bin/python" -m pip check','true')
    mock='''set -Eeuo pipefail
hash=fixture
fail(){ echo "$*"; exit 1; }
work="$ROOT/work"
systemctl(){
 case $1 in
 is-enabled) return 1;;
 is-active) if [[ $MODE == no-bot && $3 == tisa@bot ]]; then return 1;fi; [[ ! -f $ROOT/stopped ]];;
 stop) touch "$ROOT/stopped";;
 start) rm -f "$ROOT/stopped";;
 esac
}
curl(){
 case ${!#} in
 */login) echo 'ورود به حساب';;
 *) if [[ $MODE == bad-assets ]];then echo failure;else cat "$appdir/static/${!#TEMP}";fi;;
 esac
}
'''.replace('cat "$appdir/static/${!#TEMP}"','local page=${!#}; cat "$appdir/static/${page##*/}"')
    def run(): return subprocess.run(['bash','-c',mock+sh],env=dict(os.environ,ROOT=td,MODE=mode),text=True,capture_output=True)
    r=run();good=mode in ('normal','no-bot','legacy')
    if mode=='legacy':assert (root/'deps').exists(),r.stderr
    assert (r.returncode==0)==good,r.stdout+r.stderr
    assert before==fingerprint() and not (root/'stopped').exists()
    assert (a/'app.py').read_text()==(Path('app.py').read_text() if good else '# old')
    if mode=='bad-key': assert 'Key mismatch' in r.stdout
    else:
        backup=next((root/'var/backups/tisa').glob('*/full.tar'))
        with tarfile.open(backup) as archive:
            for p,h in before.items(): assert hashlib.sha256(archive.extractfile(str(p)[1:]).read()).digest()==h
        assert ('tisa@bot' in (backup.parent/'services').read_text())==(mode!='no-bot')
        if good: assert 'Already up to date' in run().stdout
        else: assert 'Unexpected content' in r.stdout+r.stderr
    print('PASS',mode,flush=True)
