"""Vérifie les fichiers publiables sans afficher les valeurs sensibles."""
from pathlib import Path
import subprocess

root = Path(__file__).resolve().parents[1]
paths = set()
for args in [["ls-files", "-z"], ["ls-files", "--others", "--exclude-standard", "-z"]]:
    paths.update(subprocess.check_output(["git", *args], cwd=root).decode().split("\0"))
values = []
for line in (root / ".env").read_text().splitlines():
    key, value = line.split("=", 1)
    if any(word in key for word in ["PASSWORD", "KEY", "SECRET"]):
        values.append(value.encode())
failures = []
for name in sorted(paths - {""}):
    path = root / name
    if path.is_file():
        content = path.read_bytes()
        if any(value in content for value in values) or str(root).encode() in content:
            failures.append(name)
print(f"Fichiers contrôlés : {len(paths - {''})} ; alertes : {len(failures)}")
if failures:
    print("\n".join(failures))
    raise SystemExit(1)
