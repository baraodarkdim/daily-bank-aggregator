from app.utils.normalizer import normalize_text

DATE_ALIASES = [
    "data", "date", "created_at", "dia", "transaction_date",
    "data_transacao", "data_criacao", "dt_transacao", "dt_criacao",
]

BANK_ALIASES = [
    "banco", "bank", "instituicao", "instituição", "provider",
    "bank_name", "nome_banco",
]

ID_ALIASES = [
    "transaction_id", "id", "txid", "tx_id", "identificador",
]

METRIC_MAP = {
    "dep_pagos": ["deposito_pago", "depositos_pagos", "dep_pagos", "deposito_pago"],
    "dep_expirados": ["deposito_expirado", "depositos_expirados", "dep_expirados"],
    "dep_devolvidos": ["deposito_devolvido", "depositos_devolvidos", "dep_devolvidos"],
    "saque_pagos": ["saque_pago", "saques_pagos", "saque_pagos"],
    "saque_rejeitados": ["saque_rejeitado", "saques_rejeitados", "saque_rejeitados"],
    "saque_devolvidos": ["saque_devolvido", "saques_devolvidos", "saque_devolvidos"],
}

ALL_METRICS = list(METRIC_MAP.keys())


class ColumnMapping:
    def __init__(self):
        self.date_col: str | None = None
        self.bank_col: str | None = None
        self.id_col: str | None = None
        self.metric_cols: dict[str, str | None] = {m: None for m in ALL_METRICS}
        self.warnings: list[str] = []
        self.detected_banks: list[str] = []
        self.is_multi_bank: bool = False


def _find_column(columns_normalized: dict[str, str], aliases: list[str]) -> str | None:
    for alias in aliases:
        norm_alias = normalize_text(alias)
        for norm_col, original_col in columns_normalized.items():
            if norm_alias == norm_col:
                return original_col
    return None


def detect_columns(columns: list[str], bank_values: list[str] | None = None) -> ColumnMapping:
    mapping = ColumnMapping()

    cols_normalized = {normalize_text(c): c for c in columns}

    mapping.date_col = _find_column(cols_normalized, DATE_ALIASES)
    if not mapping.date_col:
        mapping.warnings.append("Coluna de data não encontrada")

    mapping.bank_col = _find_column(cols_normalized, BANK_ALIASES)

    mapping.id_col = _find_column(cols_normalized, ID_ALIASES)

    for metric_key, aliases in METRIC_MAP.items():
        found = _find_column(cols_normalized, aliases)
        mapping.metric_cols[metric_key] = found
        if not found:
            mapping.warnings.append(f"Métrica '{metric_key}' não encontrada — será assumida como 0")

    if mapping.bank_col and bank_values:
        unique_banks = sorted(set(str(b).strip() for b in bank_values if str(b).strip()))
        mapping.detected_banks = unique_banks
        mapping.is_multi_bank = len(unique_banks) > 1

    return mapping
