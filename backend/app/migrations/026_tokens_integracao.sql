-- Integração com o Jarvis: credencial restrita e registro de operações idempotentes.
-- Só aditiva: duas tabelas novas, nenhuma coluna ou linha de tabela existente é tocada.
--
-- tokens_integracao: o token (`fcint_` + 32 bytes urlsafe) nunca é gravado. Só o
-- SHA-256 dele, os 10 primeiros caracteres (para o dono reconhecer qual é qual na
-- listagem) e os escopos. Revogar grava `revogado_em`; a linha fica para auditoria.
-- Quem cria, lista e revoga é a linha de comando no servidor (`python -m
-- app.token_integracao`): nenhuma rota HTTP emite credencial.
CREATE TABLE tokens_integracao (
  id INTEGER PRIMARY KEY,
  nome TEXT NOT NULL UNIQUE,
  prefixo TEXT NOT NULL,
  hash_sha256 TEXT NOT NULL UNIQUE,
  escopos TEXT NOT NULL CHECK (escopos <> ''),   -- 'leitura', 'pagar' ou 'leitura,pagar'
  criado_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  ultimo_uso_em TEXT,
  revogado_em TEXT
);

-- integracao_operacoes: a chave de idempotência, a impressão digital do pedido e a
-- resposta dada. É gravada na MESMA transação do pagamento: ou o pagamento e a chave
-- existem juntos, ou nenhum dos dois. As chaves não são podadas: poucas linhas, e
-- podar reabriria o risco de pagar duas vezes com uma chave antiga.
CREATE TABLE integracao_operacoes (
  chave TEXT PRIMARY KEY,
  token_id INTEGER NOT NULL REFERENCES tokens_integracao(id),
  impressao TEXT NOT NULL,
  rota TEXT NOT NULL,
  status_http INTEGER NOT NULL,
  resposta_json TEXT NOT NULL,
  criado_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
