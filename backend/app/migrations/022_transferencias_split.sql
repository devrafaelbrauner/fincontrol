-- Transferências entre contas + desdobramento de lançamentos + conta no parcelado.
--
-- ── Transferências ──────────────────────────────────────────────────────────
-- O money move de um bolso para o outro SEM ser despesa nem receita. A
-- migration 012 disse que saldo (estoque) e fluxo (lançamentos) são eixos
-- independentes, e que "transferência entre contas" era um dos motivos pelos
-- quais a variação de saldo NÃO deveria virar lançamento — aqui ela vira um
-- registro próprio, que explica a variação sem poluir categorias, orçamentos,
-- dashboards ou análises: `transferencias` não é `lancamentos_variaveis` e
-- nenhuma agregação de despesas lê esta tabela.
--
-- A quitação de fatura de cartão é o caso que a 021 deixou pendente ("pagamento
-- de fatura é a entrega seguinte"): quando o DESTINO é um cartão, a transferência
-- significa "paguei esta fatura com dinheiro que saiu da ORIGEM". Nada de
-- validação extra de forma/tipo nesse caso — um pagamento não é compra, e a
-- regra cartão × forma ('pix' não passa por fatura) existe para compras;
-- aplicá-la aqui recusaria justamente o pix que quita o cartão.
--
-- FKs das contas SEM `ON DELETE`, igual ao `conta_id` da 021: excluir conta com
-- transferências falha na FK e o router devolve 409 explicando — apagar a conta
-- e deixar as transferências apontando para o nada seria a mesma mentira por
-- omissão que a 021 recusou para lançamentos.
--
-- `CHECK (conta_origem_id <> conta_destino_id)`: mover dinheiro de uma conta
-- para ela mesma não move nada; é sempre um dedo torto no formulário (ou no
-- POST), e o CHECK de coluna enxerga os dois valores da MESMA linha, então a
-- invariável mora aqui — o router confere antes para poder dar 422 legível.
--
-- `versao` com a técnica das migrations 013/018 (contador INTEGER, nunca
-- `atualizado_em`: CURRENT_TIMESTAMP tem resolução de um segundo e duas edições
-- rápidas compartilhariam a "versão").
CREATE TABLE transferencias (
  id INTEGER PRIMARY KEY,
  data TEXT NOT NULL,
  valor_cents INTEGER NOT NULL CHECK (valor_cents > 0),
  conta_origem_id INTEGER NOT NULL REFERENCES contas_bancarias(id),
  conta_destino_id INTEGER NOT NULL REFERENCES contas_bancarias(id),
  descricao TEXT,
  criado_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  atualizado_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  versao INTEGER NOT NULL DEFAULT 1,
  -- (o parser do SQLite só aceita tabela-constraint DEPOIS das colunas)
  CHECK (conta_origem_id <> conta_destino_id)
);

-- A listagem por período e o "aparece se for origem OU destino" vivem aqui.
CREATE INDEX idx_transferencias_data ON transferencias (data);
CREATE INDEX idx_transferencias_destino ON transferencias (conta_destino_id, data);

-- ── Desdobramento (split) ───────────────────────────────────────────────────
-- Semântica (decidida aqui, implementada em routers/variaveis.py):
--
-- Desdobrar o lançamento P o transforma em CONTÊINER: `desdobrado = 1` e P
-- some de toda listagem, agregação e ordenação de despesas — cada consulta
-- que soma `lancamentos_variaveis` precisa filtrar `desdobrado = 0`, porque o
-- valor histórico de P continua gravado nele (é o que "desfazer" restaura sem
-- recálculo). Os filhos são lançamentos COMUNS com `pai_id = P` e a soma dos
-- valores deles igual, no ato, ao valor de P: entram em tudo como linhas
-- normais, por isso as mesmas consultas NÃO filtram `pai_id IS NULL` — filho
-- tem valor próprio e deve contar.
--
-- SEM re-sincronização: se um filho for editado ou apagado depois, a soma dos
-- filhos pode divergir de P, e P mantém o valor histórico intacto. "Desfazer"
-- apaga os filhos que restarem e restaura P como ele era — a quantia exibida
-- ao desfazer é a que P sempre guardou, não o que os filhos somam hoje. É
-- menos elegante do que manter a soma travada, e é deliberado: re-sincronizar
-- significaria editar dinheiro do usuário em consequência da edição de outro
-- lançamento, e num app de finanças isso é exatamente o que ninguém quer que
-- aconteça "por baixo".
--
-- `ON DELETE CASCADE` na FK de pai: deletar o contêiner deleta os filhos junto
-- (o router recusa o DELETE direto do pai com 409 apontando para "desfazer";
-- o CASCADE é a rede de quem apaga em massa — por exemplo
-- `DELETE ... WHERE parcelamento_id = ?` do excluir-parcelado, que alcançaria
-- um pai desdobrado e, sem cascata, estouraria a FK no meio de uma operação
-- legítima). Também é o que permite ao conftest zerar a tabela com um
-- `DELETE FROM lancamentos_variaveis` sem depender do plano de execução.
ALTER TABLE lancamentos_variaveis ADD COLUMN pai_id INTEGER REFERENCES lancamentos_variaveis(id) ON DELETE CASCADE;
ALTER TABLE lancamentos_variaveis ADD COLUMN desdobrado INTEGER NOT NULL DEFAULT 0;

-- Desfazer e o badge do pai na lista buscam filhos por pai.
CREATE INDEX idx_variaveis_pai ON lancamentos_variaveis (pai_id);

-- ── Parcelado + conta ───────────────────────────────────────────────────────
-- O parcelado aceita `conta_id` desde sempre nas PARCELAS (coluna da 021 —
-- `POST /variaveis/parcelado` só não repassava). O cabeçalho recebe a mesma
-- conta por coerência de grupo: "de onde saiu essa compra em N×" é uma
-- pergunta do parcelamento, não de cada mês, e é ela que a tela de consulta
-- do grupo responde sem juntar 48 linhas.
ALTER TABLE parcelamentos ADD COLUMN conta_id INTEGER REFERENCES contas_bancarias(id);
