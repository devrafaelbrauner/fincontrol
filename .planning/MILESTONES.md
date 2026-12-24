# Milestones

## v1 Endurecimento (Shipped: 2026-12-23)

**Phases completed:** 6 phases, 35 plans, 12 tasks

**Delivered:** endurecimento do FinControl 1.2.1 em 4 frentes (segurança, bugs, testes, dívida técnica), sem features novas; 29/29 requisitos, auditoria `passed`.

**Stats:** 309 commits desde a tag `v1.2.1`; 240 arquivos fora de `.planning/` alterados (+33.627 / −1.030 linhas); linha do tempo 2026-12-19 → 2026-12-23. Git range: `v1.2.1..milestone-v1`.

**Known deferred items at close:** dívida aceita (provas em aparelho/VPS reais, `RELEASES_PAT` ausente, `VALIDATION.md` draft nas fases 1–5) — ver `milestones/v1-MILESTONE-AUDIT.md`.

**Key accomplishments:**
- `ruff==0.17.7` fixado com hashes, `ruff.toml` explícita (E4,E7,E9,F + PLC0415 só em `app/main.py`), 7 achados reais corrigidos, imports de `main.py` no topo e passo `ruff` ligado no job `backend` do `Testes`.
- ESLint 10.16.0 lint-only (`npm run lint`, `--max-warnings 0`, só `rules-of-hooks` + `exhaustive-deps`) ligado no job `frontend` do `Testes`; bug real de ordem de hooks em `Sparkline` corrigido e travado por teste; 3 erros e 6 avisos restantes zerados sem tocar lógica.
- Importador coberto com OFX SGML latin-1, OFX XML e três CSVs reais, dedupe ponta a ponta, fronteiras exatas de 200/201 bytes e 2000/2001 linhas, e PNG/ZIP/PDF renomeados rejeitados com 422.
- Id da fila gerado pela própria loja (IndexedDB v3, autoIncrement keyPath `id`) dentro da transação de escrita, com migração v1/v2 para v3 que preserva todo item legível.
- Um 429 durante a sincronização vira erro retentável: o item volta como `erro`, o drain para sem dizer "Sem conexão", e a nova tentativa só acontece depois do `Retry-After` (segundos ou data HTTP, clamp 1 s a 5 min, padrão 60 s), via guarda em `sincronizar()` e um único timer.
- Hero da Visão geral com ramo `zerado` (três valores em 0): rótulo `Saldo do mês`, cor neutra, parágrafo literal sem economia/vermelho e sem FioDoMes; casos parciais protegidos por testes de regressão.
- O replay da fila offline passa por `navigator.locks.request(..., {ifAvailable: true})`: duas abas com a mesma fila no IndexedDB enviam cada escrita uma vez só.
- Varredura closed-world sobre `iter_route_contexts(app.routes)` com registro explícito de 26 rotas, 22 exceções classificadas, espião em `conferir_versao` (26 casos) e controles negativos com app sintético — sem tocar código de produção.
- `app/segredos.py` guarda um retrato imutavel dos segredos que sobrevive a limpeza do ambiente; JWT (7 pontos) e chave mestra Fernet leem por ele, e producao/desktop/android falham fechado em vez de cair na chave publica.
- `import app.main` virou puro: `inicializar()` (validar → retratar → migrar → avisar, idempotente) é a única porta de boot, chamada pelo lifespan (VPS), por `desktop.py`, por `android.py` e pelo `conftest.py`, com a guarda do desktop construída tardiamente a partir do retrato dos segredos.
- A suite do backend passa em ordem aleatoria (sementes 1-5), com `-p no:randomly` e com `-k desktop`: `no_ar` ficou por funcao, o teste de boot do desktop afirma comportamento (nao le codigo-fonte) e `pytest-randomly==5.1.0` entrou no lock de dev com hashes, com a CI rodando os tres modos.
- `preflight.sh check` falha incondicionalmente sem chave pública age válida e sem o binário `age`, e `deploy.sh` instala o backend só com `pip install --require-hashes -r requirements.lock`.

---
