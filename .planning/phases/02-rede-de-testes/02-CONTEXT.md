# Phase 2: Rede de Testes - Context

**Gathered:** 2026-12-19
**Status:** Ready for planning
**Mode:** Smart discuss (autonomous) — decisões técnicas reversíveis auto-decididas; nenhuma pergunta de preferência

<domain>
## Phase Boundary

Os pontos que os refactors e as correções seguintes vão tocar têm teste que falha quando o comportamento muda. Requisitos: TEST-01, TEST-02, TEST-03, TEST-04, TEST-06. Só testes (e o mínimo de fixture/config de teste); nenhuma feature nova e nenhuma mudança de comportamento de produção. TEST-05 (independência de ordem) pertence à Fase 4 e fica fora.

Critérios de sucesso do ROADMAP:
1. Testes de boot e resume do `main.tsx` em `main.test.tsx`; `Login.test.tsx` só testa o Login.
2. Testes das páginas principais e do `AddTransacaoModal` cobrindo criar, editar e excluir.
3. `/auth/login` testado com o limiter ligado (429 com `Retry-After`); `conftest.py` documenta quais testes desligam o limiter.
4. `cripto.py`, `setup_user.py`, `gerar_vapid.py`, `dashboard.py` e `ics.py` com teste direto no backend.
5. Importador com OFX/CSV realistas, respeitando `MAX_LINHAS` e `LIMITE_ARQUIVO_BYTES`, rejeitando binário renomeado.

</domain>

<decisions>
## Implementation Decisions

### Auto-decididas (reversíveis, técnicas)
- Frontend: vitest 4 + jsdom + Testing Library já usados (`Login.test.tsx`, `Modal.test.tsx`); seguir esse padrão, arquivos `*.test.tsx` ao lado do código. Mockar `api.ts`/rede no limite do módulo, nunca o componente testado.
- Backend: pytest com os fixtures de `conftest.py` existentes; um arquivo `test_<modulo>.py` por módulo sem teste direto (`test_cripto.py`, `test_setup_user.py`, `test_gerar_vapid.py`, `test_dashboard.py`, `test_ics.py`).
- Mover (não duplicar) os testes de boot/resume de `Login.test.tsx` para `main.test.tsx`; o comportamento testado permanece idêntico.
- Limiter: teste do 429 ligando o limiter só dentro do teste (fixture explícita) e restaurando depois; `conftest.py` ganha comentário/tabela dos testes que o desligam.
- Importador: fixtures OFX/CSV realistas pequenas em `backend/tests/fixtures/`; limites exercitados com os valores reais de `MAX_LINHAS`/`LIMITE_ARQUIVO_BYTES` (ou monkeypatch deles para valores pequenos); binário renomeado (ex.: PNG/ZIP com extensão `.csv`/`.ofx`) deve ser rejeitado.
- Testes novos devem falhar quando o comportamento muda (assert em comportamento observável, sem testar fiação/echo).
- Nenhum teste novo depende de ordem de execução; sem rede real; sem relógio real quando houver data (fixar).

### Claude's Discretion
Escolha de quais páginas contam como "principais" (Dashboard, Entradas, Variaveis, ContasFixas no mínimo), granularidade dos casos, nomes de fixtures. Se um teste revelar bug real, registrar em SUMMARY (não corrigir código de produção nesta fase, salvo trivial e necessário) — correções pertencem às Fases 3–5.

</decisions>

<code_context>
## Existing Code Insights

Veja mapa em `.planning/codebase/`. Testes existentes: `frontend/src/**/*.test.ts(x)`, `backend/tests/test_*.py` (incl. `test_limite_429.py`, `test_importador.py`, `test_limite_corpo.py`). CI `testes.yml` roda pytest, tsc, vitest, eslint e ruff (Fase 1) — os testes novos devem passar nesses gates.

</code_context>

<specifics>
## Specific Ideas

Nenhuma além dos critérios de sucesso. Código de teste e comentários em português, como o resto do repo.

</specifics>

<deferred>
## Deferred Ideas

- TEST-05 (ordem aleatória, `test_desktop_modo.py`/`test_desktop_boot.py`) — Fase 4.
- Correção de bugs achados pelos novos testes — Fases 3–5.

</deferred>
