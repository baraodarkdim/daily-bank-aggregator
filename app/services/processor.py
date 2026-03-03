import io
import pandas as pd
from pathlib import Path

from app.services.column_mapper import ColumnMapping, ALL_METRICS
from app.utils.normalizer import clean_numeric


def read_file(file_bytes: bytes, filename: str) -> pd.DataFrame:
    ext = Path(filename).suffix.lower()
    if ext == ".csv":
        for encoding in ("utf-8", "latin-1", "cp1252"):
            try:
                df = pd.read_csv(io.BytesIO(file_bytes), encoding=encoding)
                return df
            except UnicodeDecodeError:
                continue
        raise ValueError("Não foi possível decodificar o CSV")
    elif ext in (".xlsx", ".xls"):
        return pd.read_excel(io.BytesIO(file_bytes), engine="openpyxl")
    else:
        raise ValueError(f"Formato não suportado: {ext}")


def _smart_parse_dates(series: pd.Series) -> pd.Series:
    """Tenta múltiplos formatos de data para não perder linhas."""
    # Tenta dayfirst=True (formato BR: DD/MM/YYYY)
    parsed_br = pd.to_datetime(series, errors="coerce", dayfirst=True)
    valid_br = parsed_br.notna().sum()

    # Tenta dayfirst=False (formato US: MM/DD/YYYY)
    parsed_us = pd.to_datetime(series, errors="coerce", dayfirst=False)
    valid_us = parsed_us.notna().sum()

    # Escolhe o formato que preservou mais linhas
    if valid_br >= valid_us:
        return parsed_br
    return parsed_us


def _remove_zero_rows(df: pd.DataFrame, metric_cols: list[str]) -> pd.DataFrame:
    """Remove linhas onde TODAS as métricas são 0."""
    mask = df[metric_cols].sum(axis=1) != 0
    return df[mask].copy()


def _add_total_row(df: pd.DataFrame, metric_cols: list[str]) -> pd.DataFrame:
    """Adiciona uma linha TOTAL no final com a soma de cada coluna."""
    total = {}
    for col in df.columns:
        if col in metric_cols:
            total[col] = df[col].sum()
        elif col == "Data":
            total[col] = "TOTAL"
        elif col == "Banco":
            total[col] = "—"
        else:
            total[col] = ""

    total_row = pd.DataFrame([total])
    return pd.concat([df, total_row], ignore_index=True)


def process_dataframe(
    df: pd.DataFrame,
    mapping: ColumnMapping,
    selected_bank: str | None = None,
) -> dict[str, pd.DataFrame]:
    if not mapping.date_col:
        raise ValueError("Coluna de data não encontrada. Impossível processar.")

    # Parse inteligente de datas (BR e US)
    df[mapping.date_col] = _smart_parse_dates(df[mapping.date_col])
    df = df.dropna(subset=[mapping.date_col]).copy()
    df["_date"] = df[mapping.date_col].dt.date

    metric_col_map: dict[str, str] = {}
    for metric_key in ALL_METRICS:
        original_col = mapping.metric_cols.get(metric_key)
        if original_col and original_col in df.columns:
            df[f"_m_{metric_key}"] = df[original_col].apply(clean_numeric)
            metric_col_map[metric_key] = f"_m_{metric_key}"
        else:
            df[f"_m_{metric_key}"] = 0.0
            metric_col_map[metric_key] = f"_m_{metric_key}"

    if mapping.id_col and mapping.id_col in df.columns:
        if mapping.bank_col and mapping.bank_col in df.columns:
            df = df.drop_duplicates(subset=[mapping.bank_col, mapping.id_col])
        else:
            df = df.drop_duplicates(subset=[mapping.id_col])

    metric_internal_cols = list(metric_col_map.values())
    final_metric_names = list(metric_col_map.keys())
    results: dict[str, pd.DataFrame] = {}

    if mapping.is_multi_bank and mapping.bank_col and mapping.bank_col in df.columns:
        grouped = df.groupby(["_date", mapping.bank_col])[metric_internal_cols].sum().reset_index()

        banks = grouped[mapping.bank_col].unique()
        for bank in banks:
            bank_df = grouped[grouped[mapping.bank_col] == bank].copy()
            bank_df = bank_df.drop(columns=[mapping.bank_col])
            bank_df = bank_df.rename(columns={"_date": "Data"})
            bank_df = bank_df.rename(columns={v: k for k, v in metric_col_map.items()})
            bank_df = bank_df.sort_values("Data").reset_index(drop=True)
            # Remover linhas zeradas
            bank_df = _remove_zero_rows(bank_df, final_metric_names)
            # Adicionar linha TOTAL
            bank_df = _add_total_row(bank_df, final_metric_names)
            safe_name = str(bank).strip().replace(" ", "_")
            results[f"{safe_name}_Diario"] = bank_df

        complete = grouped.copy()
        complete = complete.rename(columns={"_date": "Data", mapping.bank_col: "Banco"})
        complete = complete.rename(columns={v: k for k, v in metric_col_map.items()})
        complete = complete.sort_values(["Data", "Banco"]).reset_index(drop=True)
        complete = _remove_zero_rows(complete, final_metric_names)
        complete = _add_total_row(complete, final_metric_names)
        results["Resultado_Completo"] = complete

    else:
        bank_label = selected_bank or "Banco"
        if mapping.bank_col and mapping.bank_col in df.columns:
            unique_vals = df[mapping.bank_col].dropna().unique()
            if len(unique_vals) == 1:
                bank_label = str(unique_vals[0]).strip()

        grouped = df.groupby("_date")[metric_internal_cols].sum().reset_index()
        grouped = grouped.rename(columns={"_date": "Data"})
        grouped = grouped.rename(columns={v: k for k, v in metric_col_map.items()})
        grouped = grouped.sort_values("Data").reset_index(drop=True)
        # Remover linhas zeradas
        grouped = _remove_zero_rows(grouped, final_metric_names)
        # Adicionar linha TOTAL
        grouped = _add_total_row(grouped, final_metric_names)

        safe_name = bank_label.replace(" ", "_")
        results[f"{safe_name}_Diario"] = grouped

    return results


def generate_excel_files(
    results: dict[str, pd.DataFrame],
    output_dir: Path,
) -> list[dict[str, str]]:
    output_dir.mkdir(parents=True, exist_ok=True)
    files = []
    for name, df in results.items():
        filename = f"{name}.xlsx"
        filepath = output_dir / filename
        df.to_excel(filepath, index=False, engine="openpyxl")
        files.append({"name": filename, "path": str(filepath)})
    return files
