---
phase: 05-endurecimento-de-autenticacao-e-api
plan: 02
subsystem: api
tags: [fastapi, slowapi, openrouter, error-opacity, log-redaction, ics]
requires:
  - phase: 04
    provides: routers/ia.py e openrouter.py estáveis; limiter singleton em auth.py
provides:
  - "ia._MENSAGENS_IA (12 chaves) e ia._falha_ia(rota, erro) -> HTTPException 502 com texto fixo"
  - "openrouter.OpenRouterNaoConfigurado e openrouter._sanitizar(texto, chave=None)"
  - "GET /calendar/{token}.ics limitado a 10/minuto por IP (429 + Retry-After 60)"
  - "test_ia_erros.py: opacidade nas 12 rotas por HTTP, guarda AST, redação de chave"
affects: [05-05, 05-08]
status: complete
commits: 4
plan_head_before: 025ff1534727c53029fe2b9ff84ac56a14c52b52
plan_head_after: aae256d
actuals:
  tokens: 14000
  tasks: 4
  commits: 4
tech-stack:
  added: []
  patterns: ["mensagem fixa por rota + detalhe só em _log.warning('%s') sanitizado na origem"]
key-files:
  created: [backend/tests/test_ia_erros.py]
  modified: [backend/app/routers/ia.py, backend/app/openrouter.py, backend/app/routers/calendario.py, backend/tests/test_ics.py]
key-decisions:
  - "_falha_ia loga só a exceção (já sanitizada) com %-lazy no logger uvicorn.error; nunca mensagens/prompt/headers"
  - "Chave de IA ausente => 502 'Configure a chave de IA em Configurações.' (texto fixo); demais falhas => mensagem fixa da rota"
  - "Sanitização antes do corte [:300], para um corte não deixar meio fragmento de chave sem o prefixo sk-"
  - "Resposta 200 sem choices vira resumo mínimo (error.message ou só chaves de topo), nunca o dicionário"
completed: 2026-12-20
requirements-completed: [SEC-06, SEC-07]
---

# Phase 5 Plan 02: Erros de IA opacos e limite do feed .ics Summary

As 12 rotas de `ia.py` devolvem 502 com mensagem fixa por rota (detalhe sanitizado só no log `uvicorn.error`), `openrouter.py` redige `sk-...`/chave exata onde o erro nasce, e o feed público `.ics` passa a aceitar 10 requisições/minuto por IP.

## Tasks

| Task | Commit | O quê |
| ---- | ------ | ----- |
| 1 (tracer) | a9c2ee1 | `_MENSAGENS_IA` (12 chaves), `_falha_ia`, `/api/ia/categorizar` de ponta a ponta; teste de corpo fixo, sentinela só no log, prompt fora do log |
| 2 | b4c0217 | as 11 rotas restantes usam `_falha_ia`; teste HTTP parametrizado nas 12 rotas + guarda AST (exatamente 12 handlers, todos com `_falha_ia` e chave existente) |
| 3 | 985f1ff | `_sanitizar`, `_resumo_resposta`, `OpenRouterNaoConfigurado`; sanitização em `extrair_json`, erro de rede, corpo de erro e resposta sem `choices` |
| 4 | aae256d | `@limiter.limit("10/minute")` no feed com `request: Request`; teste da 11ª requisição = 429 contando 404 |

## Verification run

- `pytest tests/test_ia_erros.py tests/test_ia_limite.py tests/test_limite_429.py tests/test_conversa_assistente.py tests/test_ia_versao.py tests/test_lembretes.py` → 62 passed, 1 skipped (após Task 2).
- `pytest tests/test_ics.py tests/test_ia_erros.py tests/test_ia_limite.py tests/test_limite_429.py` → 49 passed (após Task 4); `ruff check .` limpo.
- Ordem aleatória (`/tmp/fcvenv12r`): test_ics, test_ia_erros, test_ia_limite, test_limite_429, test_conversa_assistente, test_lembretes, test_desktop_modo → 124 passed, 1 skipped.
- Mutações (arquivos commitados copiados para /tmp, mutados e restaurados): `str(erro)` no helper (Task 1) falha o teste; `perguntar` revertida para `str(e)` falha o caso parametrizado e a guarda AST; `resp.text[:300]` sem `_sanitizar` falha 3 testes de chave; remoção de `@limiter.limit` falha o teste `limite`.
- Gates: `HTTPException(502, str(e))` = 0 em ia.py; `raise _falha_ia(` = 12; `{dados}` = 0 em openrouter.py.
- Suíte completa não rodada (cabe ao join da onda).

## Deviations from Plan

**1. [Rule 1 - Bug na premissa do plano] `openrouter.categorizar` engole `OpenRouterError`** — a sugestão é opcional e devolve `None`, então `/api/ia/categorizar` nunca produz 502 pelo provedor falho (retorna 200). O teste do tracer injeta a falha em `openrouter.categorizar` (além de `chamar`/`chamar_json`) para alcançar o handler; o comportamento best-effort de `categorizar` foi mantido. O handler segue convertido (contagem 12 do plano) e coberto.

**2. Teste de rede: aserção ajustada** — como a chave exata é trocada por `***` antes da regex, o teste de erro de rede afirma `***` (não `sk-***`).

**3. Advisory `deploy/preflight.sh gen` (FERNET_KEY)** — pertence ao plano 05-01 (o irmão), não a este; não toquei em preflight.sh.

**Nota sobre `commits:`** — árvore compartilhada com o 05-01; o intervalo `plan_head_before..HEAD` contém commits do 05-01. Os 4 contados são só os do 05-02 (a9c2ee1, b4c0217, 985f1ff, aae256d).

## Known Stubs

None.

## Threat Flags

None — nenhuma superfície nova; T-05-05..T-05-09 mitigadas.

## Self-Check: PASSED

- backend/tests/test_ia_erros.py, 05-02-SUMMARY.md presentes; commits a9c2ee1, b4c0217, 985f1ff, aae256d presentes no histórico.
