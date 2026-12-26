---
phase: 02-rede-de-testes
verified: 2026-12-24T02:28:34Z
status: passed
score: 5/5 must-haves verified
covered_files:
  - ".planning/phases/02-rede-de-testes/02-01-PLAN.md"
  - ".planning/phases/02-rede-de-testes/02-01-SUMMARY.md"
  - ".planning/phases/02-rede-de-testes/02-02-PLAN.md"
  - ".planning/phases/02-rede-de-testes/02-02-SUMMARY.md"
  - ".planning/phases/02-rede-de-testes/02-03-PLAN.md"
  - ".planning/phases/02-rede-de-testes/02-03-SUMMARY.md"
  - ".planning/phases/02-rede-de-testes/02-04-PLAN.md"
  - ".planning/phases/02-rede-de-testes/02-04-SUMMARY.md"
  - ".planning/phases/02-rede-de-testes/02-05-PLAN.md"
  - ".planning/phases/02-rede-de-testes/02-05-SUMMARY.md"
  - ".planning/phases/02-rede-de-testes/02-06-PLAN.md"
  - ".planning/phases/02-rede-de-testes/02-06-SUMMARY.md"
  - ".planning/phases/02-rede-de-testes/02-07-PLAN.md"
  - ".planning/phases/02-rede-de-testes/02-07-SUMMARY.md"
  - ".planning/phases/02-rede-de-testes/02-08-PLAN.md"
  - ".planning/phases/02-rede-de-testes/02-08-SUMMARY.md"
  - "backend/tests/conftest.py"
  - "backend/tests/test_cripto.py"
  - "backend/tests/test_dashboard.py"
  - "backend/tests/test_gerar_vapid.py"
  - "backend/tests/test_ia_limite.py"
  - "backend/tests/test_ics.py"
  - "backend/tests/test_importador.py"
  - "backend/tests/test_importador_limites.py"
  - "backend/tests/test_limite_429.py"
  - "backend/tests/test_login_429.py"
  - "backend/tests/test_setup_user.py"
  - "frontend/src/components/AddTransacaoModal.test.tsx"
  - "frontend/src/main.test.tsx"
  - "frontend/src/pages/ContasFixas.test.tsx"
  - "frontend/src/pages/Dashboard.test.tsx"
  - "frontend/src/pages/Entradas.test.tsx"
  - "frontend/src/pages/Login.test.tsx"
  - "frontend/src/pages/Variaveis.test.tsx"
covered_digest: "v4:sha256:fc594447be2ee7386a5fc1240858c15ab287ed5bb476ec8910b0ebe14fd6ddfa"
behavior_unverified: 0
overrides_applied: 0
re_verification:
  previous_status: passed
  previous_score: 5/5
  gaps_closed: []
  gaps_remaining: []
  regressions: []
---

# Phase 2: Rede de Testes Verification Report

**Phase Goal:** Os pontos que os refactors e as correções seguintes vão tocar têm teste que falha quando o comportamento muda
**Verified:** 2026-12-24T02:28:34Z
**Status:** passed
**Re-verification:** Yes — digest desatualizado: fases 3–5 mexeram em testes cobertos e o audit acrescentou `requirements-completed` aos SUMMARY 02-06/02-07

### O que mudou desde a verificação de 2026-12-19 (`git diff aa6149c HEAD`)

- **SUMMARY 02-06 e 02-07:** só ganharam `requirements-completed: [TEST-04]` (91fea4e, higiene do marco). É bookkeeping, nenhuma verdade muda.
- **`conftest.py`** (9202739, 04-05): o import de `app.main` deixou de ter efeitos e o conftest passou a chamar `inicializar()` uma vez. A tabela de quem liga/desliga o limiter continua lá e ganhou linhas para `test_ics.py` (liga via `limiter_ligado`) e `test_ia_erros.py`. A fixture única `limiter_ligado` foi mantida. Truth 3 continua valendo.
- **`test_login_429.py`** (c1106d4, SEC-02): a docstring agora registra que o teto é só por IP, e entrou `test_ip_esgotado_nao_tranca_o_dono_em_outro_ip` (dois `TestClient` com `client=` diferentes). Os asserts originais (5×401, 6ª = 429 + `Retry-After: 60`, reset → 200) seguem iguais. É a evolução que a fase 2 previa: o teste original não fixava o decorador, por isso o SEC-02 pôde separar as camadas sem quebrá-lo.
- **`test_cripto.py`** (92e761c, 04-03): a chave mestra passou a vir do retrato de `segredos`. Os testes agora trocam `cripto.chave_mestra` em vez de `_MASTER_KEY`/env, e os casos (ida e volta, outra chave → `None`, chave explícita e derivada) continuam iguais. Truth 4 continua valendo.
- **`test_setup_user.py`** (6a06c98, 05-03): o teste de 2FA passou a afirmar que só o slot cifrado é gravado e que `inicializar()` é chamado (via `totp_segredo`). Continua sendo teste direto do módulo.
- **`test_ics.py`** (aae256d, SEC-07): ganhou o 429 do feed público. É acréscimo, e os testes diretos de `ics.py` estão intactos.
- **`Dashboard.test.tsx`** (5428817, 03-04): o texto do mês zerado **agora é fixado** no novo describe "mês zerado (BUG-03)". A proibição da fase 2 ("não fixar o texto do BUG-03") valia enquanto o bug estava aberto. A fase 3 corrigiu o BUG-03 e fixou o texto novo de propósito, o que é o desfecho esperado e não um re-pin indevido.
- **`Login.test.tsx`** (472ae8d, 05-04): ganhou o describe "login sem depender de booleanos de passkey" (mock `entrarComPasskey`, sem `temPasskey`). Continua testando só o Login: as menções a `main` são comentários de cópia de helper, sem import de `main` nem de `ReactDOM`. Truth 1 continua valendo.
- **Sem alteração:** `main.test.tsx`, `AddTransacaoModal`, `ContasFixas`, `Entradas`, `Variaveis`, `test_dashboard`, `test_gerar_vapid`, `test_importador*`, `test_limite_429`, `test_ia_limite` e as 5 fixtures (`git diff --stat` vazio). Truths 2 e 5 seguem pelos mesmos arquivos.
- **Testes da fase reexecutados no HEAD:** backend `python -m pytest` nos 10 arquivos (`-p no:randomly`, venv 3.12) → **143 passed**; frontend `npx vitest run` nos 7 arquivos → **88 passed**.
- A seção "Código de produção inalterado" abaixo descreve o estado da fase 2 em si (`76f1ae4..aa6149c`). As fases 3–6 alteraram código de produção depois disso, como planejado.

## Goal Achievement

Postura adversarial: partiu-se de "meta não atingida" e os SUMMARYs foram ignorados como evidência. Cada teste foi lido no código; o código de produção foi comparado com a base `76f1ae4`; e, para provar que os testes **falham quando o comportamento muda** (a meta literal da fase), foram feitas mutações temporárias no código de produção, todas revertidas (`git status` limpo fora de `.planning/`).

### Observable Truths (ROADMAP Success Criteria)

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | Boot e resume do `main.tsx` vivem em `main.test.tsx`; `Login.test.tsx` só testa o Login | ✓ VERIFIED | `frontend/src/main.test.tsx` (165 linhas) tem `describe.each` de boot (servidor/desktop/android × tranca / "Entrar com senha" preservando a fila / marca de login por senha) e o describe de resume Android (LIMITE_RESUME_MS, antes e depois do limite), com `import("./main")` real. `git diff 76f1ae4 HEAD -- Login.test.tsx` mostra exatamente esses blocos **removidos** do Login junto com os mocks de `sessao/servidor/biometria/backendLocal/estadoOffline/estado/App` e o `import ../main`; restam só 3 testes de "saídas do Login" e o `describe.each` de plataforma/passkey. Nenhuma referência a `main` ou `ReactDOM` sobra em `Login.test.tsx`. |
| 2 | Testes das páginas principais e do `AddTransacaoModal` cobrindo criar, editar e excluir | ✓ VERIFIED | **Criar:** `AddTransacaoModal.test.tsx` cobre os 4 tipos (despesa `/variaveis`, receita recorrente `/entradas`, conta fixa `/contas-fixas`, parcelada `/variaveis/parcelado`) afirmando corpo JSON exato (centavos, data fixada), validação sem rede (descrição vazia, valor 0/abc, parcelas 1/73, dia 0/32) e erro do servidor preservando campos. **Editar:** `ContasFixas` (modal Editar → `PATCH /contas-fixas/11` com `If-Match: conta_versao=8`, distinto da `versao` do lançamento=2), `Variaveis` (PATCH de categoria simples/parcela-grupo/parcela-só-ela, conta, `null` explícito, desdobrar), `Entradas` (PATCH `conta_id`, `null`). **Excluir:** `Entradas`, `Variaveis` (3 formas: simples, parcela, compra inteira com `parcelamento_versao`), `ContasFixas` (`conta_versao`); todas com confirmação recusada (sem rede), 409 (aviso sem estilo de erro + recarga) e erro comum (toast de erro, sem recarga). `Dashboard` cobre 6 meses, saldo ±, mês zerado sem NaN, vencimentos "sem valor", orçamentos 80/100%, erro e "Analisar mês". O modal não tem editar/excluir na UI; as páginas têm. |
| 3 | `/auth/login` testado com limiter ligado (429 + `Retry-After`) e `conftest.py` documenta quem desliga o limiter | ✓ VERIFIED | `backend/tests/test_login_429.py`: 5 × 401, 6ª = 429 com `Retry-After == "60"` e corpo `{"detail": "Muitas tentativas…"}`; senha certa na 6ª também é 429; após `auth.limiter.reset()` volta a 200; tentativa dentro do limite não traz `Retry-After`. **Não afirma decorador** (docstring declara isso de propósito; nenhuma menção a por-IP/global nos asserts). Fixture única `limiter_ligado` em `conftest.py` (reset na entrada e saída); as 3 cópias locais foram removidas (`test_importador.py`) ou renomeadas para `ia_sem_rede` dependendo da central (`test_ia_limite.py`, `test_limite_429.py`). Tabela na docstring de `banco_limpo` confere com `grep limiter backend/tests`: cada arquivo (login_429, limite_429, ia_limite, importador, access_revogavel inline com try/finally, webauthn desliga só login) existe e usa o mecanismo descrito. **Mutação:** comentar os 2 decoradores `@limiter.limit` de `/login` → `test_login_429.py` 3 falhas, 1 passa (o teste do "dentro do limite"). |
| 4 | `cripto.py`, `setup_user.py`, `gerar_vapid.py`, `dashboard.py`, `ics.py` têm teste direto | ✓ VERIFIED | `test_cripto.py` (ida e volta com unicode, não-determinismo, claro ausente, lixo/vazio → `None`, outra chave → `None`, `_master_key` explícita e derivada de SHA-256 do `SECRET_KEY`); `test_setup_user.py` (política de senha, confirmação, hash aceito pelo `auth.ph`, 2FA liga/desliga com URI `otpauth` igual ao segredo gravado, refresh antigo → 401, cancelamento via KeyboardInterrupt/EOFError não altera nada); `test_gerar_vapid.py` (2 linhas, 65/32 bytes base64url sem padding, pública deriva da privada via `ec.derive_private_key`, aceita por `py_vapid.sign`, unicidade; não interpola a privada em mensagem); `test_dashboard.py` (401, 400, zeros, saldo = entradas−fixas−variáveis, desdobrado excluído, idempotência, vazamento entre meses, compromisso parcial/quitado/sem valor/sem data/inativo, ordenação, status do relógio); `test_ics.py` (RFC 5545: estrutura, 7 competências, dia 31, VALARM, pago ✅, inativa, meta, escape, dobra ≤75 octetos, DTSTAMP, compromisso) **mais** a rota pública `/calendar/<token>.ics` com cliente genuinamente anônimo (token errado/não-ASCII 404, regenerar invalida o antigo). |
| 5 | Importador com OFX/CSV realistas, respeita `MAX_LINHAS` e `LIMITE_ARQUIVO_BYTES`, rejeita binário renomeado | ✓ VERIFIED | `backend/tests/fixtures/` tem 5 arquivos reais (OFX SGML latin-1 com acentos — o teste prova que não decodifica em UTF-8 —, OFX XML, CSV `;` com BOM/R$/parênteses, CSV com ponto decimal, CSV com linha inválida); asserts com data/centavos/sinal/descrição calculados à mão, não copiados do parser. `MAX_LINHAS`: 2000 grava, 2001 → 422 e nada gravado (literais, não a constante). `LIMITE_ARQUIVO_BYTES`: N aceita, N+1 → 413 (com a constante monkeypatchada para 200; o valor real de 10 MiB só é exercido acima do limite pelo `test_arquivo_grande_demais_e_413` pré-existente). Binário renomeado (PNG/ZIP/PDF × `.csv`/`.ofx`) → 422 "arquivo ilegável", banco intocado. **Mutação:** `MAX_LINHAS = 2001` → `test_confirmar_com_2001_linhas…` falha (200 ≠ 422). |

**Score:** 5/5 truths verified (0 present-but-behavior-unverified)

### Código de produção inalterado

`git diff --name-only 76f1ae4 HEAD` filtrando fora `.planning/`, `*.test.tsx`, `backend/tests/**` → **vazio**. Os 44 arquivos alterados são: planejamento (`.planning/**`), `backend/tests/**` (testes, `conftest.py`, 5 fixtures) e `frontend/src/**/*.test.tsx`. Nenhum arquivo de `backend/app/` nem de `frontend/src/` não-teste mudou. (O working tree tem `.planning/ROADMAP.md`, `STATE.md` e `state.json` modificados pelo orquestrador; fora do escopo de produção.)

### Testes afirmam comportamento observável (não tautologias)

- Todos os testes de frontend mocam **só** `api` (o resto de `../api` — `brl`, `paraCents`, `ehConflito`, `hojeISO` — segue real), usam um "servidor" mutável cujo GET seguinte reflete a escrita, e afirmam o contrato do fio (método, caminho, corpo JSON, `If-Match` com a versão certa) mais o efeito visível (linha some, toast, KPI recalculado).
- Os tests de `If-Match` usam **versões deliberadamente distintas** (lançamento vs conta vs parcelamento), logo errar a versão falha.
- **Mutação frontend:** trocar `l.conta_versao` por `l.versao` em `ContasFixas.tsx:66` e `i.parcelamento_versao` por `i.versao` em `Variaveis.tsx:129` → exatamente 2 testes falharam ("excluir confirmado manda DELETE com If-Match de conta_versao", "excluir a compra parcelada inteira…"); reverti.
- Backend: asserts com valores calculados à mão, sem importar a constante/lógica sob teste para se auto-confirmar (exceção consciente: `Fernet`/`hashlib` no teste de `_master_key` recomputam a derivação de forma independente).
- Sem `.skip`, `xit`, `it.todo`, `pytest.mark.skip`, `TODO/FIXME/XXX/TBD/HACK` nos arquivos alterados.

### Prohibitions / pontos de atenção solicitados

| Item | Resultado |
|------|-----------|
| Texto do BUG-03 **não** fixado | ✓ (no fechamento da fase 2; depois a fase 3 corrigiu o BUG-03 e fixou o texto novo, ver re-verificação acima) `grep -i "fecha o m[eê]s\|com economia"` em `frontend/src` testes → nenhuma ocorrência. O teste do "mês zerado" (`Dashboard.test.tsx:127-140`) afirma só ausência de `NaN/undefined/Infinity` e `R$ 0,00` no herói e comenta explicitamente que rótulo e frase ficam de fora por causa do BUG-03. O único pin é `"Economia mensal"` para saldo **positivo** (R$ 2.500,00), caso que o BUG-03 (todos os valores zerados) não altera. |
| Teste do 429 de login não afirma o decorador | ✓ ver Truth 3; `test_login_429.py` só observa status, `Retry-After` e corpo. O SEC-02 (fase 5) pode separar teto por IP/global sem quebrar o teste. |

### Required Artifacts (de `must_haves.artifacts` dos 8 PLANs, `verify.artifacts`)

| Plano | Artefatos | Status |
|-------|-----------|--------|
| 02-01 | `main.test.tsx`, `Login.test.tsx` | ✓ 2/2 |
| 02-02 | `Entradas.test.tsx`, `AddTransacaoModal.test.tsx` | ✓ 2/2 |
| 02-03 | `Variaveis.test.tsx` | ✓ 1/1 |
| 02-04 | `ContasFixas.test.tsx`, `Dashboard.test.tsx` | ✓ 2/2 |
| 02-05 | `conftest.py` (`def limiter_ligado`), `test_login_429.py` | ✓ 2/2 |
| 02-06 | `test_cripto.py`, `test_setup_user.py`, `test_gerar_vapid.py` | ✓ 3/3 |
| 02-07 | `test_dashboard.py`, `test_ics.py` | ✓ 2/2 |
| 02-08 | `test_importador_limites.py`, fixtures | ✓ 2/2 |

### Key Link Verification

`verify.key-links` devolveu `all_verified: false` em todos os planos porque a ferramenta procura o **caminho literal** do alvo no texto do teste ("Target not referenced in source"), e os testes ligam ao código de produção por import de módulo (`from app import setup_user`, `import("./main")`, `vi.mock("../api")`), não por string de caminho. Verificado manualmente: cada teste importa e executa o módulo-alvo real (e as mutações acima provam o elo `teste → produção` em `auth.py`, `importador.py`, `ContasFixas.tsx`, `Variaveis.tsx`). Elo `test_login_429 → conftest` (fixture `limiter_ligado` injetada por nome) e `test_limite_429 → conftest` (`ia_sem_rede` depende de `limiter_ligado`) conferidos em leitura. Resultado: WIRED (limitação da ferramenta, não gap).

### Data-Flow Trace (Level 4)

N/A — fase só adiciona testes; não renderiza dados dinâmicos de produção.

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
|----------|---------|--------|--------|
| Testes novos do backend | `/tmp/fcvenv12/bin/python -m pytest tests/test_login_429.py test_limite_429 test_ia_limite test_cripto test_setup_user test_gerar_vapid test_dashboard test_ics test_importador test_importador_limites -q` | 139 passed | ✓ PASS |
| Testes novos do frontend | `npx vitest run` nos 7 arquivos alterados | 7 files, 78 tests passed | ✓ PASS |
| Re-verificação backend (HEAD ff4c880) | `/tmp/v6/venv/bin/python -m pytest` nos mesmos 10 arquivos `-q -p no:randomly` | 143 passed | ✓ PASS |
| Re-verificação frontend (HEAD ff4c880) | `npx vitest run` nos 7 arquivos | 7 files, 88 tests passed | ✓ PASS |
| Teste de login 429 detecta remoção do teto | decoradores comentados | 3 failed, 1 passed | ✓ PASS (falha como deve) |
| `MAX_LINHAS` fronteira | `MAX_LINHAS=2001` | 1 failed | ✓ PASS (falha como deve) |
| `If-Match` de conta/parcelamento | versão trocada | 2 failed | ✓ PASS (falha como deve) |

Suítes completas (backend 796 passed/1 skipped; frontend 271 passed; ruff+eslint+tsc limpos) foram executadas pelo orquestrador e **não** foram reexecutadas aqui.

### Probe Execution

Step 7c: SKIPPED — a fase não declara probes (`scripts/*/tests/probe-*.sh`).

### Requirements Coverage

| Requirement | Source Plan | Description | Status | Evidence |
|-------------|-------------|-------------|--------|----------|
| TEST-01 | 02-01 | boot e resume do `main.tsx` em `main.test.tsx` | ✓ SATISFIED | Truth 1 |
| TEST-02 | 02-02, 02-03, 02-04 | páginas principais e `AddTransacaoModal`: criar, editar, excluir | ✓ SATISFIED | Truth 2 |
| TEST-03 | 02-05 | rate limit de `/auth/login` com limiter ligado; `conftest.py` deixa claro quem o desliga | ✓ SATISFIED | Truth 3 |
| TEST-04 | 02-06, 02-07 | `cripto`, `setup_user`, `gerar_vapid`, `dashboard`, `ics` com teste direto | ✓ SATISFIED | Truth 4 |
| TEST-06 | 02-08 | importador com OFX/CSV realistas, `MAX_LINHAS`, `LIMITE_ARQUIVO_BYTES`, binário renomeado | ✓ SATISFIED | Truth 5 |

TEST-05 pertence à Fase 4 (não verificado aqui, corretamente não reivindicado). Sem requisitos órfãos: `REQUIREMENTS.md` mapeia exatamente TEST-01..04 e TEST-06 à Fase 2 e todos aparecem nos `requirements:` dos planos.

### Anti-Patterns Found

Nenhum bloqueador. Debt markers (`TBD|FIXME|XXX`) e `TODO|HACK|skip|todo`: nenhum nos arquivos da fase.

### Advisory (informativo, não bloqueia)

| # | Observação | Categoria |
|---|-----------|-----------|
| 1 | `test_limite_de_bytes_aceita_exatamente_n_e_recusa_n_mais_1` monkeypatcha `LIMITE_ARQUIVO_BYTES=200`: a fronteira exata é provada para o mecanismo, não para os 10 MiB reais (mutante `read(LIMITE+2)` é equivalente e sobrevive, porque `len > LIMITE` ainda barra). O valor real é coberto só acima do limite pelo teste pré-existente. Aceitável: arquivos de 10 MiB por teste seriam lentos. | cobertura |
| 2 | O `/analisar` do importador não tem teto de linhas (só `/confirmar` tem); documentado no docstring do arquivo e no SUMMARY 02-08; nenhum teste afirma o contrário. | lacuna conhecida de produção, fora do escopo da fase de testes |
| 3 | Helpers `emPlataforma`/`capturarNavegacao` duplicados entre `main.test.tsx` e `Login.test.tsx` (convenção do repo: fixtures inline por arquivo; comentados como cópia). | estilo |

### Evidência externa pendente (não bloqueante)

CI do GitHub no PR `gsd/phase-2` está sendo executada pelo orquestrador; tratada como evidência pendente, não como item de verificação humana nem bloqueador.

### Human Verification Required

Nenhum.

### Gaps Summary

Sem gaps. A meta da fase — que os pontos tocados pelos refactors/bugs seguintes tenham teste que **falha quando o comportamento muda** — foi demonstrada por mutação nos três eixos mais sensíveis (teto de login, `MAX_LINHAS`, versões do `If-Match`), com o código de produção comprovadamente intocado desde `76f1ae4`.

---

_Verified: 2026-12-24T02:28:34Z (inicial: 2026-12-19T16:30:00Z)_
_Verifier: Claude (gsd-verifier)_
