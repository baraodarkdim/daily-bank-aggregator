import io
import pandas as pd
import pytest
from pathlib import Path

from app.utils.normalizer import normalize_text, clean_numeric
from app.services.column_mapper import detect_columns
from app.services.processor import read_file, process_dataframe, generate_excel_files


# ===== normalizer tests =====

class TestNormalizeText:
    def test_removes_accents(self):
        assert normalize_text("Depósito Pago") == "deposito_pago"

    def test_lowercase_and_spaces(self):
        assert normalize_text("  Transaction Date  ") == "transaction_date"

    def test_special_chars(self):
        assert normalize_text("data/criação") == "data_criacao"

    def test_empty(self):
        assert normalize_text("") == ""

    def test_non_string(self):
        assert normalize_text(None) == ""
        assert normalize_text(123) == ""


class TestCleanNumeric:
    def test_integer(self):
        assert clean_numeric(100) == 100.0

    def test_float(self):
        assert clean_numeric(99.5) == 99.5

    def test_string_with_comma(self):
        assert clean_numeric("1.234,56") == 1234.56

    def test_string_with_dot(self):
        assert clean_numeric("1234.56") == 1234.56

    def test_currency_symbols(self):
        assert clean_numeric("R$ 1.500,00") == 1500.0

    def test_empty_string(self):
        assert clean_numeric("") == 0.0

    def test_garbage(self):
        assert clean_numeric("abc") == 0.0

    def test_none(self):
        assert clean_numeric(None) == 0.0


# ===== column_mapper tests =====

class TestDetectColumns:
    def test_detects_standard_columns(self):
        cols = ["Data", "Banco", "Deposito Pago", "Saque Pago", "transaction_id"]
        mapping = detect_columns(cols)
        assert mapping.date_col == "Data"
        assert mapping.bank_col == "Banco"
        assert mapping.id_col == "transaction_id"
        assert mapping.metric_cols["dep_pagos"] == "Deposito Pago"
        assert mapping.metric_cols["saque_pagos"] == "Saque Pago"

    def test_detects_accented_columns(self):
        cols = ["created_at", "instituição", "Depósito Expirado"]
        mapping = detect_columns(cols)
        assert mapping.date_col == "created_at"
        assert mapping.bank_col == "instituição"
        assert mapping.metric_cols["dep_expirados"] == "Depósito Expirado"

    def test_missing_date_warns(self):
        cols = ["Banco", "Deposito Pago"]
        mapping = detect_columns(cols)
        assert mapping.date_col is None
        assert any("data" in w.lower() for w in mapping.warnings)

    def test_missing_metrics_warns(self):
        cols = ["Data"]
        mapping = detect_columns(cols)
        assert len(mapping.warnings) >= 6

    def test_multi_bank_detection(self):
        cols = ["Data", "Banco", "Deposito Pago"]
        banks = ["FP", "StarkBank", "FP", "StarkBank"]
        mapping = detect_columns(cols, banks)
        assert mapping.is_multi_bank is True
        assert set(mapping.detected_banks) == {"FP", "StarkBank"}

    def test_single_bank_detection(self):
        cols = ["Data", "Banco", "Deposito Pago"]
        banks = ["FP", "FP", "FP"]
        mapping = detect_columns(cols, banks)
        assert mapping.is_multi_bank is False


# ===== processor tests =====

def _make_csv_bytes(df: pd.DataFrame) -> bytes:
    return df.to_csv(index=False).encode("utf-8")


class TestProcessorSingleBank:
    def test_single_bank_aggregation(self):
        df = pd.DataFrame({
            "Data": ["2024-01-01", "2024-01-01", "2024-01-02"],
            "Deposito Pago": [100, 200, 150],
            "Saque Pago": [50, 30, 80],
        })
        content = _make_csv_bytes(df)
        loaded = read_file(content, "test.csv")
        mapping = detect_columns(list(loaded.columns))
        results = process_dataframe(loaded, mapping, selected_bank="FP")

        assert "FP_Diario" in results
        result_df = results["FP_Diario"]
        # 2 data rows + 1 TOTAL row = 3
        assert len(result_df) == 3
        row1 = result_df[result_df["Data"].astype(str) == "2024-01-01"]
        assert row1["dep_pagos"].values[0] == 300
        assert row1["saque_pagos"].values[0] == 80

    def test_total_row_exists(self):
        df = pd.DataFrame({
            "Data": ["2024-01-01", "2024-01-02"],
            "Deposito Pago": [100, 200],
            "Saque Pago": [50, 80],
        })
        content = _make_csv_bytes(df)
        loaded = read_file(content, "test.csv")
        mapping = detect_columns(list(loaded.columns))
        results = process_dataframe(loaded, mapping, selected_bank="FP")

        result_df = results["FP_Diario"]
        last_row = result_df.iloc[-1]
        assert str(last_row["Data"]) == "TOTAL"
        assert last_row["dep_pagos"] == 300
        assert last_row["saque_pagos"] == 130


class TestProcessorMultiBank:
    def test_multi_bank_split(self):
        df = pd.DataFrame({
            "Data": ["2024-01-01", "2024-01-01", "2024-01-01", "2024-01-02"],
            "Banco": ["FP", "StarkBank", "FP", "StarkBank"],
            "Deposito Pago": [100, 200, 50, 300],
            "Saque Pago": [10, 20, 15, 40],
        })
        content = _make_csv_bytes(df)
        loaded = read_file(content, "test.csv")
        bank_values = loaded["Banco"].tolist()
        mapping = detect_columns(list(loaded.columns), bank_values)
        results = process_dataframe(loaded, mapping)

        assert "FP_Diario" in results
        assert "StarkBank_Diario" in results
        assert "Resultado_Completo" in results

        fp = results["FP_Diario"]
        # 1 data row + 1 TOTAL = 2
        assert fp["dep_pagos"].values[0] == 150
        assert str(fp.iloc[-1]["Data"]) == "TOTAL"

        sb = results["StarkBank_Diario"]
        # 2 data rows + 1 TOTAL = 3
        assert len(sb) == 3


class TestProcessorEdgeCases:
    def test_missing_metric_columns(self):
        df = pd.DataFrame({
            "Data": ["2024-01-01"],
            "Deposito Pago": [100],
        })
        content = _make_csv_bytes(df)
        loaded = read_file(content, "test.csv")
        mapping = detect_columns(list(loaded.columns))
        results = process_dataframe(loaded, mapping, selected_bank="Test")

        result_df = results["Test_Diario"]
        # data row has dep_pagos=100 (not all zero), so it stays
        assert result_df["dep_pagos"].values[0] == 100

    def test_text_values_coerced(self):
        df = pd.DataFrame({
            "Data": ["2024-01-01"],
            "Deposito Pago": ["abc"],
        })
        content = _make_csv_bytes(df)
        loaded = read_file(content, "test.csv")
        mapping = detect_columns(list(loaded.columns))
        results = process_dataframe(loaded, mapping, selected_bank="X")
        # All zeros → row removed, only TOTAL left
        assert len(results["X_Diario"]) == 1
        assert str(results["X_Diario"].iloc[0]["Data"]) == "TOTAL"

    def test_invalid_dates_dropped(self):
        df = pd.DataFrame({
            "Data": ["2024-01-01", "invalid", "2024-01-02"],
            "Deposito Pago": [100, 200, 300],
        })
        content = _make_csv_bytes(df)
        loaded = read_file(content, "test.csv")
        mapping = detect_columns(list(loaded.columns))
        results = process_dataframe(loaded, mapping, selected_bank="Z")
        # 2 valid data rows + 1 TOTAL = 3
        assert len(results["Z_Diario"]) == 3

    def test_duplicate_removal(self):
        df = pd.DataFrame({
            "Data": ["2024-01-01", "2024-01-01"],
            "transaction_id": ["tx1", "tx1"],
            "Deposito Pago": [100, 100],
        })
        content = _make_csv_bytes(df)
        loaded = read_file(content, "test.csv")
        mapping = detect_columns(list(loaded.columns))
        results = process_dataframe(loaded, mapping, selected_bank="B")
        # 1 data row + 1 TOTAL = 2
        assert results["B_Diario"]["dep_pagos"].values[0] == 100

    def test_no_date_column_raises(self):
        df = pd.DataFrame({"Deposito Pago": [100]})
        content = _make_csv_bytes(df)
        loaded = read_file(content, "test.csv")
        mapping = detect_columns(list(loaded.columns))
        with pytest.raises(ValueError, match="data"):
            process_dataframe(loaded, mapping)

    def test_zero_rows_removed(self):
        df = pd.DataFrame({
            "Data": ["2024-01-01", "2024-01-02", "2024-01-03"],
            "Deposito Pago": [100, 0, 200],
            "Saque Pago": [50, 0, 30],
        })
        content = _make_csv_bytes(df)
        loaded = read_file(content, "test.csv")
        mapping = detect_columns(list(loaded.columns))
        results = process_dataframe(loaded, mapping, selected_bank="T")
        result_df = results["T_Diario"]
        # 2 data rows (day 2 removed) + 1 TOTAL = 3
        assert len(result_df) == 3
        dates = result_df["Data"].astype(str).tolist()
        assert "2024-01-02" not in dates

    def test_us_format_dates_preserved(self):
        """Dates after day 12 should NOT be dropped even in US format."""
        df = pd.DataFrame({
            "Data": ["01/05/2024", "01/15/2024", "01/25/2024"],
            "Deposito Pago": [100, 200, 300],
        })
        content = _make_csv_bytes(df)
        loaded = read_file(content, "test.csv")
        mapping = detect_columns(list(loaded.columns))
        results = process_dataframe(loaded, mapping, selected_bank="US")
        result_df = results["US_Diario"]
        # 3 data rows + 1 TOTAL = 4 (none dropped)
        assert len(result_df) == 4


class TestExcelGeneration:
    def test_generates_files(self, tmp_path):
        df = pd.DataFrame({
            "Data": ["2024-01-01", "TOTAL"],
            "dep_pagos": [100, 100],
            "dep_expirados": [10, 10],
            "dep_devolvidos": [5, 5],
            "saque_pagos": [50, 50],
            "saque_rejeitados": [3, 3],
            "saque_devolvidos": [1, 1],
        })
        results = {"Test_Diario": df}
        files = generate_excel_files(results, tmp_path)
        assert len(files) == 1
        assert files[0]["name"] == "Test_Diario.xlsx"
        assert Path(files[0]["path"]).exists()

        loaded = pd.read_excel(files[0]["path"])
        assert len(loaded) == 2
        assert loaded["dep_pagos"].values[0] == 100
