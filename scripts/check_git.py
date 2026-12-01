"""Audit local sans affichage des valeurs : arbre publiable, index et historique optionnel."""
import argparse
import ast
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
GITLEAKS = ROOT / '.local/tools/gitleaks'
SENSITIVE = re.compile(r'password|passwd|(?:^|_)pwd|token|secret|api[_-]?key|webhook|fernet', re.I)
ASSIGNMENT = re.compile(r'''(?i)\b([\w-]*(?:password|passwd|token|secret|api_key|webhook|fernet_key)[\w-]*)\b["']?\s*(?:=(?!=)|:)\s*(?:(["'])(.*?)\2|([^\s#,'"\n]+))''')
SQL_PASSWORD = re.compile(r"(?i)\bPASSWORD\s+'([^']+)'")
DSN = re.compile(r'postgres(?:ql)?(?:\+\w+)?://[^\s:/]+:([^@\s]+)@', re.I)
DYNAMIC = re.compile(r'(?:\$\{[A-Z_][A-Z_0-9]*\}|\{[A-Za-z_][A-Za-z_0-9]*\})')


def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT)


def local_values():
    values = set()
    env = ROOT / '.env'
    if env.exists():
        for line in env.read_text().splitlines():
            key, sep, value = line.partition('=')
            if sep and SENSITIVE.search(key) and value.strip():
                values.add(value.strip().encode())
    home = ROOT / '.local/airflow'
    for path in home.glob('*password*.json*'):
        def collect(obj):
            if isinstance(obj, dict):
                for value in obj.values(): collect(value)
            elif isinstance(obj, str) and obj: values.add(obj.encode())
        collect(json.loads(path.read_text()))
    return values


def custom_scan(name, data, scope, values):
    findings = []
    path = Path(name)
    if (path.name == 'AGENTS.md' or (path.name.startswith('.env') and path.name != '.env.example') or path.name.startswith('.pgpass') or path.name in ('secrets.toml','credentials.json') or any(part in ('.venv','.local') for part in path.parts)):
        findings.append((scope, name, 1, 'fichier-local-interdit-dans-git'))
    raw_lines = list(enumerate(data.decode(errors='replace').splitlines(), 1))
    for number, line in raw_lines:
        if any(value in line.encode() for value in values):
            findings.append((scope, name, number, 'secret-local-actif'))
    lines = raw_lines
    if path.suffix == '.py':
        tree = ast.parse(data.decode())
        lines = [(node.lineno, node.value) for node in ast.walk(tree) if isinstance(node, ast.Constant) and isinstance(node.value, str)]
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str) and node.value.value:
                if any(isinstance(target, ast.Name) and SENSITIVE.search(target.id) for target in node.targets):
                    findings.append((scope, name, node.lineno, 'valeur-sensible-litterale'))
            if isinstance(node, ast.keyword) and node.arg and SENSITIVE.search(node.arg) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str) and node.value.value:
                findings.append((scope, name, node.value.lineno, 'valeur-sensible-litterale'))
    for number, line in lines:
        if any(value in line.encode() for value in values):
            findings.append((scope, name, number, 'secret-local-actif'))
        if str(ROOT) in line:
            findings.append((scope, name, number, 'chemin-personnel'))
        for match in ASSIGNMENT.finditer(line):
            value = match.group(3) or match.group(4)
            sql_reference = re.fullmatch(r"(?i)PASSWORD\s+:\s*[\"\'][A-Za-z_][A-Za-z_0-9]*[\"\']", match.group())
            template = re.fullmatch(r"\{\{\s*env_var\([\"\'][A-Z_][A-Z_0-9]*[\"\']\)\s*\}\}", value or "")
            # Expressions calculées, variables ou références SQL, jamais valeurs de remplacement.
            if value and not sql_reference and not template and not DYNAMIC.fullmatch(value) and not value.startswith(('os.environ', 'env_var(', '$', ':', 'secrets.', 'base64.', 're.compile(')):
                findings.append((scope, name, number, 'valeur-sensible-litterale'))
        for match in SQL_PASSWORD.finditer(line):
            findings.append((scope, name, number, 'mot-de-passe-sql-litteral'))
        for match in DSN.finditer(line):
            if not DYNAMIC.fullmatch(match.group(1)):
                findings.append((scope, name, number, 'mot-de-passe-dsn-litteral'))
    return findings


def gitleaks_snapshot(files, scope):
    findings = []
    with tempfile.TemporaryDirectory(prefix='scan-', dir=ROOT/'.local/security') as temp:
        base = Path(temp)
        tree = base/'tree';tree.mkdir()
        for name, data in files.items():
            path = tree/name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        report = base/'report.json'
        result = subprocess.run([str(GITLEAKS), 'dir', str(tree), '--redact=100', '--no-banner', '--report-format=json', '--report-path='+str(report)], cwd=ROOT, capture_output=True)
        if result.returncode not in (0, 1):
            raise RuntimeError('Échec Gitleaks ; contrôle bloqué sans sortie sensible')
        for entry in json.loads(report.read_text()) if report.exists() else []:
            name = Path(entry['File'])
            name = str(name.relative_to(tree)) if name.is_absolute() else str(name)
            findings.append((scope, name, entry['StartLine'], 'gitleaks:'+entry['RuleID']))
    return findings


def audit(staged_only=False, history=False):
    os.umask(0o077)
    (ROOT/'.local/security').mkdir(parents=True, exist_ok=True)
    if not GITLEAKS.is_file():
        raise RuntimeError('Gitleaks absent : exécuter scripts/install_security.py ; contrôle bloqué')
    values = local_values()
    scopes = {}
    if not staged_only:
        names = set(git('ls-files','-z').decode().split('\0') + git('ls-files','--others','--exclude-standard','-z').decode().split('\0'))-{''}
        scopes['travail'] = {name:(ROOT/name).read_bytes() for name in names if (ROOT/name).is_file() and not (ROOT/name).is_symlink()}
        if any((ROOT/name).is_symlink() for name in names):
            raise RuntimeError('Lien symbolique publiable : examen manuel requis')
    names = git('ls-files','-z').decode().split('\0')
    scopes['index'] = {name:git('show',':'+name) for name in names if name}
    findings = []
    for scope, files in scopes.items():
        for name, data in files.items(): findings.extend(custom_scan(name,data,scope,values))
        findings.extend(gitleaks_snapshot(files,scope))
        print(f'{scope} : {len(files)} fichiers contrôlés')
    if history:
        commits = git('rev-list','--all','--reflog').decode().splitlines()
        for commit in commits:
            for entry in git('ls-tree','-r','-z',commit).split(b'\0'):
                if not entry: continue
                meta, name = entry.split(b'\t',1)
                kind, oid = meta.split()[1:]
                if kind==b'blob': findings.extend(custom_scan(name.decode(),git('cat-file','blob',oid.decode()),commit[:12],values))
        report=ROOT/'.local/security/history.json'
        result=subprocess.run([str(GITLEAKS),'git','.', '--log-opts=--all --reflog','--redact=100','--no-banner','--report-format=json','--report-path='+str(report)],cwd=ROOT,capture_output=True)
        if result.returncode not in (0,1):raise RuntimeError('Audit historique Gitleaks en échec')
        for entry in json.loads(report.read_text()) if report.exists() else []:
            findings.append((entry['Commit'][:12],entry['File'],entry['StartLine'],'gitleaks:'+entry['RuleID']))
        print(f'historique : {len(commits)} commits, toutes références locales et reflogs')
    findings=sorted(set(findings))
    for scope,name,line,rule in findings:
        print(f'{scope} | {name}:{line} | {rule}')
    print(f'Alertes : {len(findings)} ; aucune valeur affichée')
    return bool(findings)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--staged', action='store_true',help='Contrôler le contenu exact de tout l’index')
    parser.add_argument('--history', action='store_true',help='Inclure toutes les références et reflogs')
    args=parser.parse_args()
    try:
        raise SystemExit(audit(args.staged,args.history))
    except (OSError,ValueError,SyntaxError,RuntimeError,subprocess.CalledProcessError):
        print('Contrôle de sécurité incomplet : commit bloqué. Aucun détail sensible affiché.')
        raise SystemExit(2)
