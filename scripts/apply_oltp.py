"""Applique le DDL OLTP dans une transaction, avec le compte ETL."""
import os
from pathlib import Path
import psycopg

if __name__ == '__main__':
    root = Path(__file__).resolve().parents[1]
    with psycopg.connect(host='127.0.0.1', port=os.environ['POSTGRES_PORT'], dbname='novashop_oltp', user='novashop_etl', password=os.environ['ETL_PASSWORD']) as conn:
        conn.execute((root / 'sql/01_oltp.sql').read_text())
    print('Schéma OLTP appliqué sans suppression de données.')
