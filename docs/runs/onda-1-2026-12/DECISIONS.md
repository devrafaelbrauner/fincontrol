# DECISIONS — onda de correções 2026-12

Opções recomendadas que foram seguidas sem perguntar (autorização do dono para seguir o recomendado). Cada
uma diz como reverter. Revisar antes de mesclar o PR citado.

| # | PR | Pergunta | Escolha (recomendada) | Motivo | Como reverter |
|---|---|---|---|---|---|
| 1 | #94 | Job Object obrigatório ou fallback com aviso? | Obrigatório no Windows: sem job o backend não sobe (mensagem em português, sem reinícios em rajada) | Windows 10+ aceita job aninhado; o EOF do stdin cobre `taskkill /F`, mas é camada única | `Sidecar.job` volta a `Option<Job>`; os dois `return falha_de_job()` viram só `registrar(..)`. **Risco**: app inutilizável em sandbox/WDAG/job restritivo (revisor) |
| 2 | #92 | Apertar a CSP do Tauri junto com o cofre? | Não: PR draft separado | Não dá para testar com o app aberto neste host; não pode bloquear a correção do cofre | Fechar o #92 |
| 3 | #89 | Quais chaves o frontend pode ler no cofre? | Só `token` e `refresh_token`; `api_base` fora | No Tauri o modo é sempre local (sem tela de servidor) | Acrescentar a chave em `CHAVES_DA_INTERFACE` (`lib.rs`) |
| 4 | #93 | Access sem `ver` (emitido antes do deploy)? | Recusado (401); o cliente renova sozinho | Conservador; `comAuth` repete após renovar | Aceitar `ver is None` em `require_auth` |
| 5 | #93 | Desativar/trocar o 2FA derruba as sessões, inclusive a atual? | Sim | Pela interface a troca é desativar + reativar; a promessa de invalidar sessões precisa valer | Remover o `_bump_refresh_version` de `mfa_desativar`/`mfa_confirmar` |
| 6 | #93 | Teto de login 30/min global? | Mantido | Anti-brute-force distribuído; trade-off com lockout registrado | — |
| 7 | #88 | Fila de escrita pendente no logout? | Descartada (perda deliberada); biometria cancelada/"Entrar com senha" mantém a fila | Evita reenviar para outra conta/servidor; mesma conta não perde dado | Tirar a limpeza da fila em `limparSessao` |
| 8 | #95 | Corrigir o `keyPath` ou mudar `gravar`? | `keyPath: "chave"` nas duas lojas, banco v2 | Menor diff; cache já usa esse formato | Banco v3 recriando a loja |
| 9 | #90 | Escopo do limite de IA | Os 5 pedidos + 3 da mesma classe paga | Mesma exposição de custo | Remover o decorator |
| 10 | #90 | OFX com DOCTYPE | Recusado (`forbid_dtd`) | OFX real não usa DTD | Tirar o argumento (entidades seguem bloqueadas) |
| 11 | #90 | `backup.sh` com remoto sem chave pública | Falha (exit 1) depois do backup local; sem envio em claro | Não vazar dado financeiro | Remover a exigência |
| 12 | #91 | Pré-release `v1.2.2-rc.1` no guarda | Compara só o número base com `VERSION` | `versao.sh` não aceita sufixo | Igualdade estrita |
| 13 | #97 | Formato/entrada do import | Zip como corpo cru (não multipart); quem importa continua logado; senha/TOTP/sessões/IA do destino preservados | Multipart grava em disco antes do auth | — |
| 14 | #96 | `apk-local.sh` e a conferência de SHA256SUMS | Mantida | Não dá para provar que a tarefa Gradle casa o regex | — |
| 15 | geral | PRs só abertos, nenhum mesclado | Sem merge | Regra do dono: só com "pode mesclar o #N" | — |
| 16 | geral | CHANGELOG/TAREFAS/MELHORIAS consolidados num PR de docs | Um PR só ao final | Evita conflito entre PRs paralelos | — |
| 17 | #97 | Ciclos de correção esgotados com 2 MÉDIOs abertos | #97 mantido como draft, `PASS COM RESSALVAS` na 3ª revisão; MÉDIOs em MELHORIAS | Contrato: máximo 2 ciclos por fatia; o resto vira item da próxima run | Marcar o PR como pronto depois de fechar os MÉDIOs |
| 18 | geral | Respostas do dono ao arquivo de pendências (2026-12-01) | Registradas em `FinControl-pendencias.md`: sem assinatura Windows/Mac/Play; só arm64; sync mantendo tudo no aparelho (canal C); sem LGPD formal; aviso antes de sair com fila pendente; reemissão de sessão no 2FA; biometria no cofre; endurecimentos pequenos | Decisões do dono | — |
| 19 | geral | Merges autorizados em lote | #87, #91, #88, #95, #89, #93, #90, #94 mesclados com squash, checks verdes e branch atualizada com a `main` | Autorização explícita do dono ('pode mesclar na ordem sugerida') | — |
| 20 | #99 | Sessão vencida: descartar ou preservar a fila? | Preservar (tokens e cache saem; a fila é reenviada após novo login); troca de servidor descarta | Quem não escolheu sair não perde edições; app single-user | `limparSessao()` sem `preservarFila` em `irParaLogin` |
| 21 | #99 | Itens recusados (4xx) no aviso de saída | Contam e nunca disparam logout automático | Evita perda silenciosa de escrita | Contar só pendentes em `contarFila` |
| 22 | #104 | Reemitir sessão ao trocar/desativar o 2FA | Só se o pedido trouxer o refresh da sessão atual; senão revoga tudo e devolve sem token | Um access roubado + código TOTP obtinha refresh de 30 dias (reproduzido na revisão) | Remover a exigência do refresh em `_revogar_e_reemitir` (reabre o ataque) |
| 23 | #104 | Rate limit nas rotas `/auth/mfa/*` | 5/min por IP | O código TOTP é adivinhável durante a vida do access | Remover o decorator |
| 24 | #103 | CORS para os apps | Sem `Allow-Credentials` para Capacitor/Tauri; app manda `credentials: "omit"` | Cada app tem seu próprio pote de cookies; reduz superfície | CORS único com `allow_credentials=True` (builds antigos do iOS/APK `nuvem` quebram se publicado antes dos apps) |
| 25 | #103 | `login/begin` em 404 | Mantido | `status` já é público; esconder exige mudar a tela de login | — |
| 26 | #102 | Órfão antigo em tabela mexida pela migração | Continua bloqueando; filha não mexida só conta pais mexidos | Sem diff antes/depois, o mais simples e seguro | Contar órfãos antes e falhar só se aumentarem |
| 27 | #100 | Semgrep/pip-audit pinados; registry `p/owasp-top-ten` não | Pinados | Scanner velho quebra com regra nova; atualizar mensalmente | `pipx install semgrep` sem versão |
| 28 | #100 | `cargo-audit` nas checks obrigatórias | Não | Advisory nova do RustSec reprovaria PR que não mexeu em dependência | `gh api` na proteção da `main` com o contexto `cargo-audit` |
| 29 | geral | Proteção da `main` | Checks `backend`, `frontend`, `tauri`, `secrets` obrigatórios e branch atualizada; sem exigir revisão; admin pode contornar | Autorização do dono (item 10 do arquivo de pendências) | `gh api -X DELETE repos/devrafaelbrauner/fincontrol/branches/main/protection` |
| 30 | geral | Merges da onda 3 | Nenhum feito; só os da lista autorizada (onda 1) | A autorização cobria a lista, não os PRs novos | — |
