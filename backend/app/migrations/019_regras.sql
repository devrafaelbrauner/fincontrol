-- Regras de automação: "SE <condições> ENTÃO <ações>" sobre lançamentos novos.
--
-- `quando` e `acoes` são JSON gravados como texto (o SQLite puro da casa não
-- tem tipo JSON; as outras tabelas guardam JSON assim também, ex. anexos.
-- dados_extraidos_json). O formato é validado na API (routers/regras.py), não
-- no banco — aqui só garantimos que existe conteúdo.
--
-- `ordem` é o desempate do motor: regras ativos rodam por (ordem, id), e a
-- última que casar vence sobre a categoria. A UI reordena trocando `ordem`.
CREATE TABLE IF NOT EXISTS regras (
  id INTEGER PRIMARY KEY,
  nome TEXT NOT NULL,
  ativa INTEGER NOT NULL DEFAULT 1,
  ordem INTEGER NOT NULL DEFAULT 0,
  quando TEXT NOT NULL,
  acoes TEXT NOT NULL,
  criado_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  atualizado_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
