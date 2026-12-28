"""Run as unprivileged user. System commands are simulated, not a live installation."""
import os, subprocess, tempfile, tarfile, base64, io, shutil
from pathlib import Path
os.chdir(Path(__file__).resolve().parent)
assert os.geteuid()!=0, 'Run unprivileged'
def check(*args,ok=True,**kwargs):
    p=subprocess.run(args,capture_output=True,text=True,**kwargs)
    if (p.returncode==0)!=ok: raise RuntimeError(p.stdout+p.stderr)
    return p.stdout
check('bash','-n','install.sh');check('bash','install.sh','--check')
raw=Path('install.sh').read_bytes()
with tempfile.TemporaryDirectory() as tmp:
    corrupt=Path(tmp)/'broken.sh'; corrupt.write_bytes(raw[:-80]);check('bash',str(corrupt),'--check',ok=False)
with tarfile.open(fileobj=io.BytesIO(base64.b64decode(raw.split(b'\n# TISA_ARCHIVE\n')[1]))) as t:
    for member in t:
        if member.isfile():assert Path(member.name).read_bytes()==t.extractfile(member).read()
print('PASS archive matches source, shell syntax, checksum and rejection of truncated file')
for mode in ['ip','domain','bad-port','bad-domain','existing','unit-failure']:
    with tempfile.TemporaryDirectory() as folder:
        root=Path(folder); sh=Path('deploy/setup.sh').read_text()
        for parent in ['/etc','/opt','/var/lib','/var/www']:
            sh=sh.replace(parent,folder+parent)
        for sub in ['etc/nginx/sites-available','etc/nginx/sites-enabled','etc/systemd/system','var/lib','opt','var/www','work']:
            (root/sub).mkdir(parents=True,exist_ok=True)
        if mode=='existing': (root/'var/lib/tisa').mkdir()
        # Replace installer-specific privileged operations with local equivalents.
        sh=sh.replace('-o tisa -g tisa','').replace('apt-get ', 'mock_packages ').replace('runuser -u tisa -- "$py" preflight.py','true').replace('python3 -m venv "$appdir/venv"','true').replace('py=$appdir/venv/bin/python','py=/bin/true')
        sh=sh.replace('>site','>"$work/site"').replace('openssl.log','"$work/openssl.log"').replace('>response','>"$work/response"').replace('-s response','-s "$work/response"').replace("'ورود به حساب' response","'ورود به حساب' \"$work/response\"")
        fake='''set -Eeuo pipefail
hash=fixture
fail(){ echo "$*";exit 1; }
mock_packages(){ :; }
id(){ return 1; }
useradd(){ :; }
getent(){ [[ $1 == ahostsv4 ]]; }
systemctl(){
 if [[ $1 == is-active && $3 == tisa ]]; then return 1; fi
 if [[ $MODE == unit-failure && $1 == is-active && $3 == tisa@alerts ]]; then return 1; fi
 return 0
}
nginx(){ :; }
certbot(){ :; }
sleep(){ :; }
curl(){ echo 'ورود به حساب'; }
'''
        # Only the initial busy-port test is stubbed; the final loop checks every unit.
        sh=sh.replace('if ! systemctl is-active --quiet tisa;', 'if false;')
        fake=fake.replace('if [[ $1 == is-active && $3 == tisa ]]; then return 1; fi','')
        env=dict(os.environ,MODE=mode,work=str(root/'work'),TISA_IP='192.0.2.4')
        answers='\n\n\nmail.example.org\n\nu@example.org\nexample\\"pass\n\n'
        if mode in ('domain','unit-failure'):answers='checks.example.org\n123:fake\nmail.example.org\n465\nu@example.org\nexample\\"pass\n\nexample-id\nsecret\n'
        if mode=='bad-domain':answers='invalid/path\n'
        if mode=='bad-port':answers=answers.replace('org\n\n','org\n70000\n')
        good=mode in ('ip','domain')
        out=check('bash','-c',fake+sh,ok=good,env=env,input=answers)
        assert (root/'etc/tisa/installed').exists()==good
        if good:
            site=(root/'etc/nginx/sites-available/tisa').read_text()
            assert 'listen 443 ssl' in site and 'proxy_pass http://127.0.0.1:8724;' in site
            config=root/'etc/tisa/tisa.env';assert config.stat().st_mode&0o777==0o600
            assert 'example' not in out.split('TISA CHECKYAR:')[0] or mode=='domain'
            assert 'gunicorn' in (root/'etc/systemd/system/tisa.service').read_text()
            assert 'already installed' in check('bash','-c',fake+sh,env=env,input='')
            if mode=='ip':
                assert 'does match' in check('openssl','x509','-in',str(root/'etc/tisa/ip.crt'),'-checkip','192.0.2.4','-noout')
            else:assert 'acme-challenge' in site
        else:
            assert {'bad-port':'Invalid SMTP','bad-domain':'Invalid domain','existing':'Existing installation','unit-failure':'Service failed: tisa@alerts'}[mode] in out
        print('PASS simulated setup:',mode)
