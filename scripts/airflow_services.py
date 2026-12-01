"""Démarrage et arrêt des seuls processus Airflow NovaShop."""
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

ROOT = Path(os.environ["NOVASHOP_ROOT"])
EXEC = ROOT / "airflow/.venv/bin/airflow"
STATE = ROOT / ".local/airflow/pids.json"
SERVICES = {"api-server": ["api-server", "--host", "127.0.0.1", "--port", os.environ["AIRFLOW_PORT"], "--workers", "1"], "scheduler": ["scheduler"], "dag-processor": ["dag-processor"]}

def owned(pid):
    try:
        proc = Path(f"/proc/{pid}")
        command = (proc / "cmdline").read_bytes()
        airflow = str(EXEC).encode() in command.split(b"\0") or command.startswith(b"airflow ")
        return airflow and (proc / "cwd").resolve() == ROOT and os.getpgid(pid) == pid
    except OSError:
        return False

pids = json.loads(STATE.read_text()) if STATE.exists() else {}
if sys.argv[1] == "start":
    for name, args in SERVICES.items():
        if owned(pids.get(name, 0)):
            print(name + " déjà actif")
            continue
        with (ROOT / "logs" / ("airflow-" + name + ".log")).open("ab") as log:
            process = subprocess.Popen([str(EXEC), *args], stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)
        pids[name] = process.pid
        STATE.write_text(json.dumps(pids))
        STATE.chmod(0o600)
        print(name + " démarré")
else:
    for name, pid in pids.items():
        if owned(pid):
            os.killpg(pid, signal.SIGTERM)
            print(name + " : arrêt demandé")
    for _ in range(30):
        if not any(owned(pid) for pid in pids.values()):
            break
        time.sleep(1)
    if any(owned(pid) for pid in pids.values()):
        raise SystemExit("Processus encore actifs : arrêt à vérifier.")
    STATE.unlink(missing_ok=True)
