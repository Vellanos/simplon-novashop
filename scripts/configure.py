"""Prépare les secrets locaux sans les afficher ni écraser une configuration."""
import base64
import os
from pathlib import Path
import secrets

root = Path(__file__).resolve().parents[1]
values = {"POSTGRES_USER": "novashop_admin", "POSTGRES_PORT": "5433", "AIRFLOW_PORT": "8081", "SLACK_WEBHOOK_URL": ""}
for key in ["POSTGRES_PASSWORD", "ETL_PASSWORD", "DBT_PASSWORD", "AIRFLOW_PASSWORD", "AIRFLOW_JWT_SECRET"]:
    values[key] = secrets.token_hex(32)
values["AIRFLOW_FERNET_KEY"] = base64.urlsafe_b64encode(secrets.token_bytes(32)).decode()
path = root / ".env"
if not path.exists():
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "w") as stream:
        stream.write("".join(f"{key}={value}\n" for key, value in values.items()))
profile = root / "dbt/profiles.yml"
if not profile.exists():
    fd = os.open(profile, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "w") as stream:
        stream.write((root / "dbt/profiles.yml.example").read_text())
print("Configuration locale disponible ; aucun secret affiché.")
