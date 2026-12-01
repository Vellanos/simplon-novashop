"""Contrôles réels PostgreSQL ; toutes les insertions sont annulées."""
import os
from pathlib import Path
import psycopg
import pytest

ROOT = Path(__file__).resolve().parents[1]
EXPECTED = {
    'clients': [('client_id','integer'),('nom','text'),('prenom','text'),('email','text'),('telephone','text'),('adresse','text'),('ville','text'),('code_postal','text'),('date_naissance','date'),('updated_at','timestamp without time zone'),('date_traitement','timestamp with time zone')],
    'categories': [('categorie_id','integer'),('libelle','text'),('updated_at','timestamp without time zone'),('date_traitement','timestamp with time zone')],
    'produits': [('produit_id','integer'),('libelle','text'),('categorie_id','integer'),('prix','numeric'),('updated_at','timestamp without time zone'),('date_traitement','timestamp with time zone')],
    'ventes': [('vente_id','integer'),('date_vente','date'),('client_id','integer'),('produit_id','integer'),('quantite','integer'),('montant','numeric'),('date_traitement','timestamp with time zone')],
}

@pytest.fixture
def conn():
    connection = psycopg.connect(host='127.0.0.1', port=os.environ['POSTGRES_PORT'], dbname='novashop_oltp', user='novashop_etl', password=os.environ['ETL_PASSWORD'])
    try:
        yield connection
    finally:
        connection.rollback()
        connection.close()

def seed(conn):
    conn.execute("INSERT INTO clients VALUES (-101,'Test','Client','test@example.com',NULL,'Adresse test','Ville test','01234','2000-01-01','2024-01-01',DEFAULT)")
    conn.execute("INSERT INTO categories VALUES (-101,'Catégorie test','2024-01-01',DEFAULT)")
    conn.execute("INSERT INTO produits VALUES (-101,'Produit test',-101,10.25,'2024-01-01',DEFAULT)")

def test_catalogue(conn):
    for table, expected in EXPECTED.items():
        rows = conn.execute("SELECT column_name,data_type,is_nullable,numeric_precision,numeric_scale,column_default FROM information_schema.columns WHERE table_schema='public' AND table_name=%s ORDER BY ordinal_position",(table,)).fetchall()
        assert [(r[0],r[1]) for r in rows] == expected
        for column,kind,nullable,precision,scale,default in rows:
            assert nullable == ('YES' if column=='telephone' else 'NO')
            if kind=='numeric':assert (precision,scale)==(12,2)
            if column=='date_traitement':assert default=='clock_timestamp()'
    constraints = conn.execute("SELECT rel.relname, c.contype, pg_get_constraintdef(c.oid) FROM pg_constraint c JOIN pg_class rel ON rel.oid=c.conrelid JOIN pg_namespace n ON n.oid=rel.relnamespace WHERE n.nspname='public' AND rel.relname IN ('clients','categories','produits','ventes')").fetchall()
    assert sum(kind=='p' for _,kind,_ in constraints)==4
    fks={(table,definition) for table,kind,definition in constraints if kind=='f'}
    assert fks=={('produits','FOREIGN KEY (categorie_id) REFERENCES categories(categorie_id)'),('ventes','FOREIGN KEY (client_id) REFERENCES clients(client_id)'),('ventes','FOREIGN KEY (produit_id) REFERENCES produits(produit_id)')}
    assert sum(kind=='c' for _,kind,_ in constraints)==3
    assert not any(kind=='u' for _,kind,_ in constraints)

@pytest.mark.parametrize('price',[-1,0])
def test_prix_refuse(conn,price):
    seed(conn)
    with pytest.raises(psycopg.errors.CheckViolation):
        conn.execute("INSERT INTO produits VALUES (-102,'Produit invalide',-101,%s,'2024-01-01',DEFAULT)",(price,))

@pytest.mark.parametrize('quantity',[0,-1,'1.5'])
def test_quantite_refusee(conn,quantity):
    seed(conn)
    with pytest.raises((psycopg.errors.CheckViolation,psycopg.errors.InvalidTextRepresentation)):
        conn.execute("INSERT INTO ventes VALUES (-101,'2024-01-15',-101,-101,%s,10.25,DEFAULT)",(quantity,))

@pytest.mark.parametrize('table',['produits','ventes_client','ventes_produit'])
def test_fk_refusee(conn,table):
    seed(conn)
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        if table=='produits':conn.execute("INSERT INTO produits VALUES (-102,'Produit invalide',-999,10,'2024-01-01',DEFAULT)")
        else:
            client,product=(-999,-101) if table=='ventes_client' else (-101,-999)
            conn.execute("INSERT INTO ventes VALUES (-101,'2024-01-15',%s,%s,1,10.25,DEFAULT)",(client,product))

@pytest.mark.parametrize('postal',['1234','123456','ABCDE','12 34'])
def test_code_postal_refuse(conn,postal):
    seed(conn)
    with pytest.raises(psycopg.errors.CheckViolation):conn.execute('UPDATE clients SET code_postal=%s WHERE client_id=-101',(postal,))

def test_acceptation_et_relance(conn):
    before = conn.execute('SELECT clock_timestamp()').fetchone()[0]
    seed(conn)
    conn.execute("INSERT INTO ventes VALUES (-101,'2024-01-15',-101,-101,1,10.25,DEFAULT)")
    postal,phone,processed=conn.execute('SELECT code_postal,telephone,date_traitement FROM clients WHERE client_id=-101').fetchone()
    assert postal=='01234' and phone is None
    assert before <= processed <= conn.execute('SELECT clock_timestamp()').fetchone()[0]
    # Une relance avec des données existantes dans la transaction doit les conserver.
    conn.execute((ROOT/'sql/01_oltp.sql').read_text())
    for table in EXPECTED:assert conn.execute(f'SELECT count(*) FROM {table} WHERE {EXPECTED[table][0][0]}=-101').fetchone()[0]==1

def test_suppression_sans_cascade(conn):
    seed(conn)
    with pytest.raises(psycopg.errors.ForeignKeyViolation):conn.execute('DELETE FROM categories WHERE categorie_id=-101')

@pytest.mark.parametrize('table', list(EXPECTED))
def test_cle_primaire_refusee(conn,table):
    seed(conn)
    conn.execute("INSERT INTO ventes VALUES (-101,'2024-01-15',-101,-101,1,10.25,DEFAULT)")
    with pytest.raises(psycopg.errors.UniqueViolation):
        conn.execute(f'INSERT INTO {table} SELECT * FROM {table}')
