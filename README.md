# DailyBankAggregator

Sistema web que recebe planilhas financeiras (.xlsx/.csv), detecta automaticamente colunas e bancos, faz soma diária de métricas e gera Excel limpo para download.

## Funcionalidades

- **Detecção automática** de colunas (Data, Banco, Métricas) com aliases flexíveis
- **Multi-banco**: separa automaticamente FP, StarkBank, etc.
- **Soma diária** de 6 métricas: Depósitos (pagos/expirados/devolvidos) e Saques (pagos/rejeitados/devolvidos)
- **Elimina linhas zeradas** automaticamente
- **Linha TOTAL** no final de cada planilha
- **Drag & Drop** para upload de arquivos
- **Auto-delete** de arquivos temporários após 15 minutos

## Stack

- **Backend**: Python 3.11+ / FastAPI / Pandas / OpenPyXL
- **Frontend**: HTML + CSS + JavaScript (SPA)

## Como rodar

```bash
# Clonar
git clone https://github.com/baraodarkdim/daily-bank-aggregator.git
cd daily-bank-aggregator

# Instalar dependências
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# Rodar
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Acesse `http://localhost:8000`

## Testes

```bash
source venv/bin/activate
python -m pytest tests/ -v
```

## Endpoints

| Método | Rota | Descrição |
|--------|------|-----------|
| `POST` | `/upload` | Envia arquivo, retorna colunas detectadas |
| `POST` | `/process/{job_id}` | Processa e gera Excel |
| `GET` | `/download/{job_id}/{filename}` | Download do arquivo |

## Licença

MIT
