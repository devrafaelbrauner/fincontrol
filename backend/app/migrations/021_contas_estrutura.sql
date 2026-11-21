-- Contas como estrutura do lançamento, e o cartão de crédito como conta com fatura.
--
-- Até aqui a conta era só ESTOQUE (migration 012: leitura de saldo, nada vinculado
-- a lançamento). Este bloco cria o vínculo lançamento → conta sem tocar na aritmética
-- de saldos: um lançamento continua não movendo saldo nenhum (a independência dos
-- dois eixos é o que a 012 decidiu), e a conta passa a responder "de onde/deste
-- instrumento isso saiu".
--
-- `tipo` abre o cartão, o dinheiro vivo e a poupança como categorias de conta, e é
-- o que decide onde a fatura faz sentido. CHECK inline porque `ALTER TABLE ADD
-- COLUMN ... CHECK` é aceito pelo SQLite em coluna nova com default constante — e
-- o default 'corrente' descreve justamente o que as contas existentes eram:
-- conta com saldo lido no banco.
ALTER TABLE contas_bancarias ADD COLUMN tipo TEXT NOT NULL DEFAULT 'corrente'
  CHECK (tipo IN ('corrente', 'poupanca', 'cartao', 'dinheiro', 'outro'));

-- Dias do ciclo do cartão. NULL para os outros tipos (daí a coluna NULLABLE, sem
-- DEFAULT). O range 1..31 NÃO vira CHECK aqui de propósito: o que vale não é a
-- coluna sozinha, é a combinação com `tipo` ('só cartão tem esses dias', 'cartão
-- exige os dois'), e um CHECK de coluna não enxerga regra contextual — a validação
-- mora no router, no mesmo lugar onde 'ativa' e o If-Match já moram. O CHECK de
-- `tipo` acima, esse sim, é invariável de coluna e por isso vive no schema.
ALTER TABLE contas_bancarias ADD COLUMN fechamento_dia INTEGER;
ALTER TABLE contas_bancarias ADD COLUMN vencimento_dia INTEGER;

-- Vínculo lançamento → conta. NULLABLE de propósito e SEM backfill: lançamento
-- histórico não tem como saber de qual conta saiu, e inventar uma (a única, a
-- mais nova, 'a do Nubank') seria dinheiro mentido por omissão de origem. Quem
-- quiser vincular o velho, vincula na edição.
--
-- Sem ON DELETE no FK: apagar uma conta com lançamentos vinculados falha na FK, e
-- é isso que queremos — o DELETE do router devolve 409 explicando, em vez de
-- apagar a conta e deixar centenas de lançamentos órfãos de origem em silêncio.
-- Para tirar a conta da tela sem perder nada, arquive (ativa = 0), como já dizia
-- a docstring do endpoint.
ALTER TABLE lancamentos_variaveis ADD COLUMN conta_id INTEGER REFERENCES contas_bancarias(id);
ALTER TABLE entradas ADD COLUMN conta_id INTEGER REFERENCES contas_bancarias(id);

-- A fatura varre a janela por (conta, data); o vínculo entra em toda listagem que
-- filtra por período.
CREATE INDEX idx_variaveis_conta_data ON lancamentos_variaveis (conta_id, data);
CREATE INDEX idx_entradas_conta_data ON entradas (conta_id, data);
