-- Lembretes pessoais. Não confundir com lembretes_enviados (007), que é o registro
-- das notificações financeiras já enviadas.
CREATE TABLE lembretes (
  -- AUTOINCREMENT: reabrir apaga a sucessora, e o id dela não pode voltar em outro
  -- lembrete (um aparelho desatualizado agiria no errado, com If-Match aceito).
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  titulo TEXT NOT NULL,
  nota TEXT,
  data TEXT,                 -- YYYY-MM-DD
  hora TEXT,                 -- HH:MM
  repeticao TEXT NOT NULL DEFAULT 'nenhuma'
    CHECK (repeticao IN ('nenhuma', 'diaria', 'semanal', 'mensal', 'anual')),
  dia_ancora INTEGER,        -- dia original (31 continua 31 depois de fevereiro)
  -- UNIQUE: concluir duas vezes nunca cria duas próximas ocorrências.
  gerado_de INTEGER UNIQUE REFERENCES lembretes(id) ON DELETE SET NULL,
  concluido_em TEXT,
  versao INTEGER NOT NULL DEFAULT 1,
  criado_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  atualizado_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CHECK (hora IS NULL OR data IS NOT NULL),
  CHECK (repeticao = 'nenhuma' OR data IS NOT NULL)
);
CREATE INDEX idx_lembretes_abertos ON lembretes (concluido_em, data);
