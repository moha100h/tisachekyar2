from pathlib import Path
import base64,io,tarfile,subprocess,os
os.chdir(Path(__file__).parent)
for script in ('install.sh','update.sh'):
    subprocess.run(['bash',script,'--check'],check=True)
    raw = base64.b64decode(Path(script).read_bytes().split(b'\n# TISA_ARCHIVE\n')[1])
    with tarfile.open(fileobj=io.BytesIO(raw)) as t:
        for m in t:
            if m.isfile(): assert t.extractfile(m).read()==Path(m.name).read_bytes()
    print(script,'matches source')
