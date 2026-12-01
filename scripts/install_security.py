"""Installe Gitleaks dans le projet et active le hook local, sans changement global."""
import hashlib
import io
import os
from pathlib import Path
import subprocess
import tarfile
import urllib.request

ROOT=Path(__file__).resolve().parents[1]
VERSION='8.30.1'
if __name__=='__main__':
    os.umask(0o077)
    previous=subprocess.run(['git','config','--local','--get','core.hooksPath'],cwd=ROOT,capture_output=True,text=True).stdout.strip()
    if previous not in ('','.githooks'):raise SystemExit('Hook existant : intégration manuelle requise, aucune modification effectuée.')
    target=ROOT/'.local/tools/gitleaks'
    target.parent.mkdir(parents=True,exist_ok=True)
    base=f'https://github.com/gitleaks/gitleaks/releases/download/v{VERSION}/'
    name=f'gitleaks_{VERSION}_linux_x64.tar.gz'
    data=urllib.request.urlopen(base+name,timeout=120).read()
    checks=urllib.request.urlopen(base+f'gitleaks_{VERSION}_checksums.txt',timeout=30).read().decode()
    expected=next(line.split()[0] for line in checks.splitlines() if line.split()[-1]==name)
    if hashlib.sha256(data).hexdigest()!=expected:raise SystemExit('Empreinte invalide ; installation interrompue.')
    with tarfile.open(fileobj=io.BytesIO(data),mode='r:gz') as archive:
        target.write_bytes(archive.extractfile('gitleaks').read())
    target.chmod(0o700)
    subprocess.run(['git','config','--local','core.hooksPath','.githooks'],cwd=ROOT,check=True)
    print('Gitleaks vérifié ; hook local activé.')
