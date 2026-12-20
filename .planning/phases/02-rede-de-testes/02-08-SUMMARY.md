---
phase: 02-rede-de-testes
plan: 08
subsystem: testing
tags: [pytest, importador, ofx, csv, fixtures, limites]
requires:
  - phase: 02-rede-de-testes (02-05)
    provides: helpers analisar/confirmar/corpo_linha em test_importador.py e limpar_movimento no conftest
provides:
  - "Cinco fixtures de arquivo reais em backend/tests/fixtures/ (OFX SGML latin-1, OFX XML, CSV ';' com BOM, CSV ponto decimal, CSV com linha inválida)"
  - "test_importador_limites.py: 17 testes (arquivos reais, dedupe, fronteiras de bytes e linhas, binário renomeado)"
affects: [fase-3-refactors, fase-5-erros-rotas-publicas-limites]
tech-stack:
  added: []
  patterns: ["fixtures de arquivo em tests/fixtures/ lidas com Path(__file__).parent", "binário gerado em memória (struct/zlib/zipfile), nada binário no git", "fronteira de limite por monkeypatch da constante lida a cada requisição"]
key-files:
  created:
    - backend/tests/test_importador_limites.py
    - backend/tests/fixtures/extrato_banco_sgml_1252.ofx
    - backend/tests/fixtures/extrato_banco_xml.ofx
    - backend/tests/fixtures/fatura_cartao_bom.csv
    - backend/tests/fixtures/extrato_ponto_decimal.csv
    - backend/tests/fixtures/extrato_linha_invalida.csv
  modified: []
key-decisions:
  - "Linha inválida no meio do CSV é afirmada como o código faz: aparece marcada erro='ignorar' (data/valor/sinal None) e fica fora do resumo.total; não é descartada em silêncio"
  - "MAX_LINHAS afirmado com literais 2000/2001 (contrato), sem monkeypatch (Field(max_length) é avaliado na definição da classe)"
patterns-established:
  - "Esperados calculados à mão a partir do arquivo de fixture, nunca copiados da saída do parser"
requirements-completed: [TEST-06]
status: complete
commits: 2
plan_head_before: cf5d4e295a73f10a5a3aad512b068ebce8d0d7b8
plan_head_after: 7c3f89e
actuals:
  tokens: 7500
  tasks: 3
  commits: 2
duration: 20min
completed: 2026-12-19
---

# Phase 2 Plan 08: Importador com arquivos reais e limites Summary

**Importador coberto com OFX SGML latin-1, OFX XML e três CSVs reais, dedupe ponta a ponta, fronteiras exatas de 200/201 bytes e 2000/2001 linhas, e PNG/ZIP/PDF renomeados rejeitados com 422.**

## Accomplishments
- Fixture OFX 1.x SGML em ISO-8859-1 verdadeiro (não é UTF-8 válido; o teste afirma isso) com 7 transações acentuadas; analisar devolve datas, centavos, sinais e descrições esperados; analisar → confirmar grava 5 variáveis + 2 entradas, e a segunda importação marca 7 duplicadas (`motivo_dup='banco'`) e insere 0.
- OFX 2.x XML (NAME vazio cai no MEMO), CSV ';' com BOM/`-R$ 1.234,56`/`(45,00)`/DD-MM-AAAA, CSV ',' com ponto decimal, linha inválida no meio, e detecção de formato pelo conteúdo (OFX como .txt, CSV como .ofx).
- Limite de bytes: com `LIMITE_ARQUIVO_BYTES=200` por monkeypatch, 200 bytes → 200 e 201 → 413.
- `/confirmar`: 2000 linhas gravam 2000 (1 linha em `importacoes`); 2001 → 422 sem gravar nada. CSV de 500 linhas ponta a ponta.
- 6 casos parametrizados de binário renomeado → 422 `arquivo ilegável`, banco intocado.

## Task Commits
1. Tasks 1-2 (fixtures) — `d809e52`
2. Tasks 1-3 (arquivo de testes completo) — `7c3f89e`

## Verification
- `pytest tests/test_importador_limites.py tests/test_importador.py` → 73 passed; `ruff check .` verde.
- Mutação `MAX_LINHAS = 2001` em `importador.py`: `test_confirmar_com_2001_linhas...` ficou vermelho (`200 == 422`), o de 2000 continuou verde; revertida com `git checkout -- backend/app/routers/importador.py`. `git diff --name-only 76f1ae4 -- backend/app` vazio.

## Achados
1. **`/importar/analisar` não tem teto de linhas** (T-02-27, aceito): só `/confirmar` aplica `MAX_LINHAS` (via `Field(max_length=MAX_LINHAS)` avaliado na definição de `ConfirmarIn`, portanto não monkeypatchável). Um arquivo com 2001+ linhas passa no analisar e o usuário só descobre o teto ao confirmar (422). Nenhum teste afirma o contrário. Candidato às Fases 3–5.
2. **DTPOSTED no formato da especificação OFX não é lido** (descoberto ao montar as fixtures; verificado chamando `_parse_ofx` direto): o parser corta data/hora em `[T\[]`, mas o OFX real escreve `YYYYMMDDHHMMSS[-3:BRT]` sem `T`. `20261103120000[-3:BRT]` vira `data=None` e a linha sai marcada `ignorar`. As fixtures usam a forma com `T` (`20261102T120000[-03:00]`), que é a que o código e `test_importador.py` já suportam; nenhum teste pina o comportamento atual do formato sem `T`. Produção não foi alterada; candidato a correção (e teste) na Fase 3/5.
3. Linha inválida no CSV não é descartada em silêncio: é devolvida como `erro='ignorar'` e fora de `resumo.total`. O comportamento é bom para o usuário; nada a corrigir. Observação: `corpo_linha` não serve para essas linhas (`valor_cents=None`), a tela precisa filtrá-las antes do confirmar.

## Deviations from Plan
None - plano executado como escrito. (Os commits foram agrupados em fixtures + arquivo de testes, em vez de um por tarefa, porque as três tarefas editam o mesmo arquivo de testes.)

## Known Stubs
None.

## Threat Flags
None.

## Self-Check: PASSED
- Seis arquivos criados existem; commits `d809e52` e `7c3f89e` presentes em HEAD; `backend/app` sem diferença da base.
