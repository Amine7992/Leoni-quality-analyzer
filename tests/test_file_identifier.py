# tests/test_file_identifier.py
from config import config
from excel.file_identifier import identify_dataframe, identify_file_type


def test_identifies_causes(causes_df):
    assert identify_dataframe(causes_df) == config.FILE_TYPE_CAUSES


def test_identifies_qm(qm_df):
    assert identify_dataframe(qm_df) == config.FILE_TYPE_QM


def test_identifies_production_log(production_df):
    assert identify_dataframe(production_df) == config.FILE_TYPE_PRODUCTION_LOG


def test_unknown_columns_return_unknown_type():
    unknown_columns = ["Foo", "Bar", "Baz"]
    assert identify_file_type(unknown_columns) == config.FILE_TYPE_UNKNOWN


def test_identification_never_uses_filename(causes_df):
    # L'identification ne prend que les colonnes en entrée : peu importe le
    # nom du fichier, seul l'ensemble de colonnes compte.
    assert identify_dataframe(causes_df) == config.FILE_TYPE_CAUSES


def test_ambiguous_signature_picks_most_specific(monkeypatch):
    # Simule une ambiguïté : deux signatures qui matchent toutes les deux le
    # même jeu de colonnes. La plus spécifique (la plus grande) doit gagner.
    monkeypatch.setitem(config.FILE_TYPE_SIGNATURES, "TYPE_A", {"X"})
    monkeypatch.setitem(config.FILE_TYPE_SIGNATURES, "TYPE_B", {"X", "Y"})
    result = identify_file_type({"X", "Y", "Z"})
    assert result == "TYPE_B"
