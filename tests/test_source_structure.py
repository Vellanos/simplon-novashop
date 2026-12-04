"""Évolution de contrat : fichiers temporaires uniquement, aucun chargement métier."""
import csv
from pathlib import Path
import sys
import pytest
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from etl import COLUMNS,read_csv,transform

@pytest.mark.parametrize('change',['add','remove','rename','reorder'])
def test_changed_columns_are_file_errors(tmp_path,change):
 columns=list(COLUMNS['categories']);values=['1','Catégorie','2024-01-01 00:00:00']
 if change=='add':columns.append('extra');values.append('nouveau')
 elif change=='remove':columns.pop(1);values.pop(1)
 elif change=='rename':columns[1]='nom_categorie'
 else:columns[0],columns[1]=columns[1],columns[0];values[0],values[1]=values[1],values[0]
 path=tmp_path/'categories.csv'
 with path.open('w',newline='') as stream:
  writer=csv.writer(stream);writer.writerow(columns);writer.writerow(values)
 with pytest.raises(ValueError,match='colonnes inattendues'):read_csv(path,COLUMNS['categories'])

def test_changed_value_type_is_row_error(tmp_path):
 path=tmp_path/'categories.csv';path.write_text('categorie_id,libelle,updated_at\ntexte,Catégorie,2024-01-01 00:00:00\n')
 rows=read_csv(path,COLUMNS['categories']);assert len(rows)==1
 with pytest.raises(ValueError,match='entier'):transform('categories',rows[0])
