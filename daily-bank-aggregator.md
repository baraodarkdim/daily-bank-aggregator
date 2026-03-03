# DailyBankAggregator

## Goal
Sistema web que recebe planilhas (.xlsx/.csv), detecta automaticamente colunas e bancos, faz soma diária de métricas financeiras e gera Excel limpo para download.

## Project Type: WEB (Backend + Frontend)

## Tech Stack
- **Backend**: Python 3.11+ / FastAPI / Pandas / OpenPyXL
- **Frontend**: HTML + Vanilla CSS + JavaScript (SPA servida pelo FastAPI)
- **Deploy**: Uvicorn (Render/Railway/VPS compatível)

## Tasks

- [ ] **Task 1**: Criar estrutura do projeto e instalar dependências → Verify: `pip install -r requirements.txt` sem erros
- [ ] **Task 2**: Implementar `utils/normalizer.py` (normalização de nomes de colunas) → Verify: testes unitários passam
- [ ] **Task 3**: Implementar `services/column_mapper.py` (detecção flexível de colunas) → Verify: testes unitários passam
- [ ] **Task 4**: Implementar `services/processor.py` (leitura, dedup, agrupamento, geração Excel) → Verify: testes unitários passam
- [ ] **Task 5**: Implementar `main.py` (endpoints POST /upload, POST /process, GET /download) → Verify: curl retorna 200
- [ ] **Task 6**: Implementar Frontend SPA (drag-drop, preview, download) → Verify: upload + download funciona no browser
- [ ] **Task 7**: Testes de integração (banco único, múltiplos, faltando colunas, valores inválidos, duplicidade) → Verify: todos passam
- [ ] **Task 8**: Segurança (CORS, limite 15MB, auto-delete 15min) → Verify: upload >15MB retorna 413

## Done When
- [ ] Upload de planilha funciona via drag-and-drop
- [ ] Sistema detecta colunas e bancos automaticamente
- [ ] Soma diária gerada corretamente
- [ ] Download de Excel limpo funciona
- [ ] 100k linhas processadas em <5s
- [ ] Arquivos auto-deletados após 15min
