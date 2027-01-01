from pathlib import Path
import tarfile, io, base64, hashlib, gzip, os
os.chdir(Path(__file__).resolve().parent.parent)
items='app.py core.py worker.py restore_cli.py studio.py showcase.py content.py academy.py growth.py smart.py mailing.py monitor.py requirements.txt templates static deploy/setup.sh deploy/unit deploy/preflight.py deploy/upgrade.sh deploy/common.sh deploy/domain.sh'.split()
b=io.BytesIO()
def normal(t):
    assert t.isdir() or t.isfile()
    t.mtime=t.uid=t.gid=0
    t.uname=t.gname=''
    t.mode=0o755 if t.isdir() else 0o644
    return t
with tarfile.open(fileobj=b,mode='w') as t:
    for item in items: t.add(item,filter=normal)
data=gzip.compress(b.getvalue(),mtime=0)
p=Path('install.sh')
p.write_bytes(Path('deploy/bootstrap').read_bytes().replace(b'__HASH__',hashlib.sha256(data).hexdigest().encode())+base64.encodebytes(data))
p.chmod(0o755)
header=Path('deploy/bootstrap').read_bytes().replace(b'installer',b'updater').replace(b'Installation stopped',b'Update stopped').replace(b'install.sh',b'update.sh').replace(b'deploy/setup.sh',b'deploy/upgrade.sh')
header=header[:header.index(b'if [[ $# != 0 ]]')]+b"[[ $# == 0 ]] || fail 'Usage: bash update.sh [--check]'\n"+header[header.index(b'[[ $EUID'):]
p=Path('update.sh')
p.write_bytes(header.replace(b'__HASH__',hashlib.sha256(data).hexdigest().encode())+base64.encodebytes(data))
p.chmod(0o755)
