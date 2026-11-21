-- Importador OFX/CSV determinístico: dedupe por origem_hash e histórico de lotes.
--
-- `origem_hash` é a impressão digital da linha COMO ELA VEIO DO ARQUIVO, e é o
-- que impõe a única coisa que um extrato não pode fazer duas vezes: lançar a
-- mesma linha duas vezes. A fórmula (computada em routers/importador.py, e é
-- ela — não este arquivo — que a define):
--
--   sha256 de f"{alvo}|{data}|{valor_cents}|{normalizar_busca(descricao)}|{conta_id ou ''}"
--
--   · alvo é 'variavel' (despesa → lancamentos_variaveis) ou 'entrada'
--     (receita → entradas): o mesmo valor/descrição nos dois lados não é o
--     mesmo lançamento, e um não deve esconder o outro no dedupe.
--   · normalizar_busca (caixa baixa, sem acento) torna 'UBER *TRIP' e
--     'uber trip' equivalentes: é a mesma semântica da busca do app, e o
--     banco do cartão costuma variar o caixa entre extratos.
--   · o hash é calculado sobre a descrição LIDA DO ARQUIVO, antes das regras
--     de automação. Se a regra reescrever a descrição, o hash não muda:
--     reimportar o mesmo extrato depois de editar uma regra continua sendo
--     deduplicado contra a linha original, não contra o resultado da regra.
--   · conta_id entra na chave: R$ 45,90 no Nubank e R$ 45,90 no Itaú são
--     lançamentos diferentes de verdade (duas contas, duas vidas), e a
--     ausência (NULL) é tratada como texto vazio para a string ser sempre
--     a mesma.
--
-- FITID do OFX fica de fora DE PROPÓSITO: é instável entre bancos (alguns
-- nem emitem), muda a cada reexportação do mesmo extrato, e um dedupe que
-- dependesse dele quebraria no arquivo de um banco novo. O hash é o FITID
-- da casa.
--
-- Índices SIMPLES em origem_hash (não uniq parcial por (data, valor_cents,
-- origem_hash)): o dedupe consulta só o hash, e a unicidade de verdade é
-- política da aplicação (a mesma linha pode existir de propósito — dois
-- pagamentos iguais no mesmo dia são dois pagamentos), então um UNIQUE aqui
-- mentiria sobre a regra do negócio.
ALTER TABLE lancamentos_variaveis ADD COLUMN origem_hash TEXT;
ALTER TABLE entradas ADD COLUMN origem_hash TEXT;
CREATE INDEX IF NOT EXISTS idx_variaveis_origem_hash ON lancamentos_variaveis (origem_hash);
CREATE INDEX IF NOT EXISTS idx_entradas_origem_hash ON entradas (origem_hash);

-- Um registro por importação confirmada: o que foi importado, de onde, e
-- quanto entrou × quanto o dedupe barrou. É a memória do "de onde veio este
-- bloco de lançamentos" — sem ela, a pergunta ' importe duplicatei o extrato
-- de setembro?' não tem resposta.
--
-- `formato` tem CHECK fechado ('ofx'/'csv'): é enum de exibição/história, o
-- mesmo padrão dos CHECKs de forma_pagamento da 001. `conta_id` é informativo
-- (a conta real é por LINHA, e um lote pode misturar contas; NULL quando
-- misto ou sem conta) e sem ON DELETE, como o resto: excluir a conta usada
-- numa importação falha na FK, que é o aviso, não o silêncio.
CREATE TABLE IF NOT EXISTS importacoes (
  id INTEGER PRIMARY KEY,
  arquivo TEXT NOT NULL,
  formato TEXT NOT NULL CHECK (formato IN ('ofx', 'csv')),
  conta_id INTEGER REFERENCES contas_bancarias(id),
  itens_inseridos INTEGER NOT NULL DEFAULT 0,
  itens_pulados INTEGER NOT NULL DEFAULT 0,
  criado_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
