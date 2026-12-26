-- TOTP cifrado em repouso (SEC-04): gatilhos que impedem recriar o segredo em texto plano.
--
-- Migration ADITIVA: nenhuma coluna nem linha é alterada. O que ela adiciona são só
-- dois gatilhos em `config`.
--
-- Slots. A partir desta fase o TOTP vive em `config` apenas cifrado com a chave Fernet
-- do app (a mesma que protege `openrouter_api_key_enc`):
--
--   · totp_secret_enc            — o segredo do MFA ativo;
--   · totp_secret_pendente_enc   — o segredo gerado em /mfa/iniciar e ainda não confirmado.
--
-- As chaves antigas `totp_secret` e `totp_secret_pendente` guardavam o segredo em claro
-- e deixam de ser lidas pelo app.
--
-- Quem migra os dados NÃO é este arquivo. O backfill é feito em Python
-- (app/totp_segredo.py, `cifrar_legado`, chamado por `inicializar()` no boot): ele lê o
-- texto plano, cifra, confere relendo e decifrando, e só então apaga a linha antiga. SQL
-- puro não tem a chave Fernet e não pode cifrar. Como os gatilhos abaixo só olham
-- INSERT e UPDATE, o plano que JÁ existe no banco no momento da migration continua lá,
-- intacto, até o backfill cifrá-lo e o DELETE apagá-lo (DELETE segue permitido, assim
-- como o `DELETE FROM config` de limpeza dos testes).
--
-- Gatilhos. Depois do backfill, qualquer escrita NOVA de `totp_secret` ou
-- `totp_secret_pendente` — INSERT, upsert `ON CONFLICT DO UPDATE` ou UPDATE (inclusive
-- renomear outra chave para esses nomes) — aborta com IntegrityError. É de propósito
-- barulhento: um build antigo depois de um rollback, uma fixture esquecida ou um caminho
-- legado falham alto em vez de recriar, sem ninguém notar, o segredo exposto no arquivo
-- do banco e nos backups. Só as duas chaves planas são afetadas (cláusula WHEN): login,
-- senha, sessão, `totp_secret_enc` e as demais chaves de `config` gravam normalmente.
--
-- AVISO DE PRÉ-DEPLOY. A chave Fernet (FINCONTROL_FERNET_KEY no servidor; o arquivo de
-- segredos no desktop/Android) precisa ser ESTÁVEL e ter backup antes de subir esta
-- versão: perdê-la torna o TOTP cifrado ilegível, e o MFA da conta precisa ser
-- reconfigurado. Faça também a cópia do banco antes do deploy. O rollback para um build
-- anterior exige restaurar essa cópia (o build antigo escreve texto plano e os gatilhos
-- o barram). O passo a passo de recuperação por modo (servidor, desktop, Android) está
-- no README.

CREATE TRIGGER totp_sem_texto_plano_ins BEFORE INSERT ON config
WHEN NEW.chave IN ('totp_secret', 'totp_secret_pendente')
BEGIN
  SELECT RAISE(ABORT, 'TOTP em texto plano não é mais gravado: use totp_secret_enc');
END;

CREATE TRIGGER totp_sem_texto_plano_upd BEFORE UPDATE OF chave, valor ON config
WHEN NEW.chave IN ('totp_secret', 'totp_secret_pendente')
BEGIN
  SELECT RAISE(ABORT, 'TOTP em texto plano não é mais gravado: use totp_secret_enc');
END;
