---
phase: 02-rede-de-testes
plan: 07
subsystem: backend-testes
tags: [pytest, dashboard, ics, calendario, TEST-04]
requires: []
provides:
  - "Teste direto de routers/dashboard.py e de ics.py com a rota pública do feed"
affects: [fase-03-bug-03, fase-04]
tech-stack:
  added: []
  patterns: ["fixture `publico` = TestClient novo (anônimo) para rotas públicas", "monkeypatch de ics.hoje para fixar a data do feed", "competências remotas (2020-01, 2099-01) em vez do mês real"]
key-files:
  created:
    - backend/tests/test_dashboard.py
    - backend/tests/test_ics.py
  modified: []
decisions:
  - "O feed público é pedido por um TestClient novo (`publico`), nunca por `autenticado`/`cliente` (mesmo objeto, já logado); o teste prova o anonimato com 401 em /api/calendario antes do 200 no feed"
  - "DTSTAMP só tem o formato afirmado (regex com Z), nunca o valor"
metrics:
  duration: "~15min"
  completed: 2026-12-19
status: complete
actuals:
  tokens: 4400
  tasks: 3
  commits: 2
plan_head_before: f22c863b16fe53195e8018cbb1bb35026cb20bed
plan_head_after: f00db7fbf386204f6e5903640c458360ce49eea9
requirements-completed: [TEST-04]
---

# Phase 2 Plan 07: Testes diretos de dashboard e ics Summary

`test_dashboard.py` (17 testes) cobre autenticação, validação de competência, saldo = entradas − fixas − variáveis, `desdobrado`, idempotência da geração de fixas e a lista de próximos vencimentos; `test_ics.py` (16 testes) cobre o feed RFC 5545 (UID, DTSTART/DTEND, alarmes, escapes, dobra de 75 octetos) e a rota pública por token com cliente genuinamente anônimo. Nenhum código de produção foi alterado.

## Tasks

| Task | Commit | Resultado |
|------|--------|-----------|
| 1 (tracer) + 2: test_dashboard.py | 7f4ddb8 | 17 testes (totais, validação, 401, desdobrado, idempotência, vazamento entre meses, próximos vencimentos, ordem) |
| 3: test_ics.py | f00db7f | 16 testes (feed + rota pública) |

## Verificação

- `pytest tests/test_dashboard.py tests/test_ics.py` → 33 passed (venv `/tmp/fcvenv12`, Python 3.12).
- `ruff check .` (backend) → verde.
- `git diff --name-only 76f1ae4 -- backend/app` → vazio; verificação de `def publico` / `TestClient(app)` / ausência de `(autenticado|cliente).get(...calendar/` → ok.
- Sanidade de mutação (revertidas com `git checkout --`):
  - `dashboard.py` sem `AND desdobrado = 0`: `test_lancamento_desdobrado_nao_entra_em_variaveis_cents` falhou (100000 em vez de 20000).
  - `ics.py` com `TRIGGER:-P` trocado por `-T`: 4 testes falharam, incluindo `test_o_alarme_so_existe_para_conta_nao_paga_com_lembrete`.

## Deviations from Plan

### Auto-fixed Issues

**1. [Execução] Tasks 1 e 2 em um único commit**
- As duas tasks editam o mesmo arquivo (`test_dashboard.py`) e foram escritas de uma vez e verdes juntas; o commit 7f4ddb8 cobre ambas. A mutação de `desdobrado` foi feita sobre o arquivo completo.

**2. [Rule 1 - Bug de teste] Regex com `$` e CRLF**
- Os regex multiline `^DTSTAMP:(.*)$` / `^SUMMARY:(.*)$` capturavam o `\r` final; ajustados para `(.*?)\r?$` antes do commit.

Testes extras além do plano (mesmos arquivos): dia de vencimento 31 em mês curto, compromisso de outro mês fora da lista, compromisso aberto vira evento no feed (com alarme) e sem data fica fora, token não-ASCII dá 404 (não 500).

## Achados (sem correção; produção fora do escopo)

- **DTSTAMP rotulado como UTC com hora local**: `ics.gerar_feed` usa `datetime.now(TZ).strftime("%Y%m%dT%H%M%SZ")` com `TZ` = America/Sao_Paulo, ou seja, hora de São Paulo com sufixo `Z` (UTC), desvio de 3 horas. RFC 5545 pede UTC com `Z`. Candidato a fase futura; o teste afirma só o formato `\d{8}T\d{6}Z`.
- `autenticado` e `cliente` do conftest são o mesmo objeto (o login grava o `Authorization` no cliente); qualquer teste de rota pública precisa de um `TestClient` novo, como a fixture `publico` daqui.

## Known Stubs

None.

## Threat Flags

None.

## Self-Check: PASSED

- backend/tests/test_dashboard.py: FOUND
- backend/tests/test_ics.py: FOUND
- 7f4ddb8, f00db7f: ancestrais de HEAD
