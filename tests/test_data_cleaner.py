# tests/test_data_cleaner.py
import pandas as pd

from excel.data_cleaner import (
    add_provenance,
    clean_dataframe,
    drop_rows_without_serial_number,
    parse_dates,
    trim_text_columns,
)


def test_parse_dates_converts_to_datetime(causes_df):
    result = parse_dates(causes_df)
    assert pd.api.types.is_datetime64_any_dtype(result["CreateTime"])
    assert result["CreateTime"].iloc[0] == pd.Timestamp("2026-06-24 08:55:11")


def test_parse_dates_invalid_format_becomes_nat():
    df = pd.DataFrame({"CreateTime": ["not-a-date", "24-06-2026 08:55:11"]})
    result = parse_dates(df)
    assert pd.isna(result["CreateTime"].iloc[0])
    assert result["CreateTime"].iloc[1] == pd.Timestamp("2026-06-24 08:55:11")


def test_trim_text_columns_strips_whitespace():
    df = pd.DataFrame({"OperatorName": ["  Alice  ", "Bob"], "Value": [1, 2]})
    result = trim_text_columns(df)
    assert result["OperatorName"].tolist() == ["Alice", "Bob"]


def test_drop_rows_without_serial_number(causes_df):
    assert causes_df["OrderNumber"].isna().sum() == 1
    result = drop_rows_without_serial_number(causes_df)
    assert result["OrderNumber"].isna().sum() == 0
    assert len(result) == len(causes_df) - 1


def test_add_provenance_columns(causes_df):
    result = add_provenance(causes_df, source_file="1234abc.xlsx", source_type="CAUSES")
    assert (result["source_file"] == "1234abc.xlsx").all()
    assert (result["source_type"] == "CAUSES").all()
    assert "import_date" in result.columns
    assert pd.api.types.is_datetime64_any_dtype(result["import_date"])


def test_clean_dataframe_full_pipeline(causes_df):
    result = clean_dataframe(causes_df, source_file="export.xlsx", source_type="CAUSES")
    assert result["OrderNumber"].isna().sum() == 0
    assert pd.api.types.is_datetime64_any_dtype(result["CreateTime"])
    assert (result["source_type"] == "CAUSES").all()
    assert len(result) == len(causes_df) - 1  # 1 ligne sans OrderNumber supprimée
