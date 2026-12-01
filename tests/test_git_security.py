"""Les valeurs de test sensibles sont générées en mémoire et ne sont jamais affichées."""
import importlib.util
from pathlib import Path
import secrets

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('check_git',ROOT/'scripts/check_git.py')
scanner=importlib.util.module_from_spec(spec)
spec.loader.exec_module(scanner)

def test_literal_and_local_secret():
    value=secrets.token_urlsafe(32)
    data=('DB_PASSWORD='+value).encode()
    results=scanner.custom_scan('fixture','\n'.encode()+data,'test',{value.encode()})
    assert {r[3] for r in results}=={'secret-local-actif','valeur-sensible-litterale'}
    assert all(value not in str(r) for r in results)

def test_short_fictitious_value_also_blocked():
    value=secrets.token_hex(2)
    assert scanner.custom_scan('fixture',('PASSWORD='+value).encode(),'test',set())

def test_runtime_references_and_versions():
    lines=["PASSWORD=", "PASSWORD=${DB_PASSWORD}", "password: \"{{ env_var('DB_PASSWORD') }}\"", "CREATE ROLE role_name PASSWORD :'db_password';", "some-secret-package==1.0.0"]
    for line in lines:assert not scanner.custom_scan('fixture',line.encode(),'test',set())

def test_sql_and_dsn_literals():
    value=secrets.token_urlsafe(20)
    for line in ["CREATE ROLE role_name PASSWORD '"+value+"';", 'postgresql://role_name:'+value+'@localhost/db']:
        assert scanner.custom_scan('fixture',line.encode(),'test',set())

def test_gitleaks_recognized_scanner():
    # Jeton à préfixe public connu ; corps aléatoire non associé à un compte.
    value='ghp_'+''.join(secrets.choice('abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789') for _ in range(36))
    results=scanner.gitleaks_snapshot({'fixture.txt':value.encode()},'test')
    assert results and any(r[3].startswith('gitleaks:') for r in results)
    assert all(value not in str(r) for r in results)

def test_hook_checks_real_index_even_when_worktree_is_corrected():
    import shutil
    import subprocess
    import tempfile
    with tempfile.TemporaryDirectory(dir=ROOT/'.local/security') as directory:
        repo=Path(directory)
        (repo/'scripts').mkdir()
        (repo/'.githooks').mkdir()
        (repo/'.local/tools').mkdir(parents=True)
        shutil.copy2(ROOT/'scripts/check_git.py',repo/'scripts/check_git.py')
        shutil.copy2(ROOT/'.githooks/pre-commit',repo/'.githooks/pre-commit')
        (repo/'.local/tools/gitleaks').symlink_to(ROOT/'.local/tools/gitleaks')
        subprocess.run(['git','init','-q'],cwd=repo,check=True)
        value=secrets.token_urlsafe(32)
        path=repo/'.env.example'
        path.write_text('DB_PASSWORD='+value+'\n')
        subprocess.run(['git','add','.env.example'],cwd=repo,check=True)
        def hook():
            result=subprocess.run([str(repo/'.githooks/pre-commit')],cwd=repo,capture_output=True,text=True)
            assert value not in result.stdout+result.stderr
            return result.returncode
        assert hook()==1
        path.write_text('DB_PASSWORD=\n')
        assert hook()==1  # L’ancienne valeur demeure dans l’index isolé.
        subprocess.run(['git','add','.env.example'],cwd=repo,check=True)
        assert hook()==0
