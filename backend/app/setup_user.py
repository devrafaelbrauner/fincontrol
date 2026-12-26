"""Configura (ou redefine) a senha e o 2FA do usuário único.

Uso: cd backend && .venv/bin/python -m app.setup_user

É o caminho de recuperação do SERVIDOR (VPS): com o 2FA ilegível (login 503 porque a
FINCONTROL_FERNET_KEY não confere com a do cadastro), responder "n" apaga os dois slots
cifrados do TOTP e responder "S" regrava o 2FA com a chave atual. O script passa por
`inicializar()`, então exige a mesma FINCONTROL_FERNET_KEY do servidor e faz o backfill
do TOTP como o boot faria. A semente do 2FA só é gravada cifrada (`totp_segredo`).

Desktop e Android NÃO têm CLI empacotada; a recuperação deles é restaurar a cópia
`backups/pre-migracao-*.db` (o backfill do boot recifra com a chave do cofre do sistema /
AndroidKeyStore) e, sem cópia, o slot do 2FA não é recuperável: a Fernet só vive nesse
cofre. Só quem roda do código-fonte, na MESMA versão do app e com `FINCONTROL_DATA`
apontando para a pasta de dados e `FINCONTROL_ENV=dev`, pode usar este script nesses
modos, e então só a resposta "n" é segura: com "S" a semente seria cifrada com a chave do
ambiente que roda o script, não com a do cofre do app, e o login seguiria em 503.

Cópias e backups anteriores à versão que cifra o TOTP (SEC-04) ainda guardam a semente
antiga em texto plano: o backfill só limpa o banco vivo. Guarde-os como segredo ou
apague-os depois de conferir o login (a documentação está no README, 'Recuperação do 2FA').
"""

import getpass
import sys

import pyotp
from argon2 import PasswordHasher

from . import totp_segredo
from .auth import SENHA_MINIMA, _bump_refresh_version, _validar_senha
from .db import connect
from .inicializacao import inicializar


def _pedir_senha() -> str:
    """Insiste até vir uma senha válida (ou Ctrl-C).

    Este é o único caminho de recuperação de acesso, e roda por SSH: abortar num
    erro de digitação obrigaria a redigitar o comando inteiro a cada tentativa.
    """
    while True:
        # A política é a do app (auth._validar_senha), não uma cópia: com um mínimo
        # próprio aqui, o script aceitaria senha que a tela recusa — ou o contrário.
        senha = getpass.getpass(f"Nova senha (mín. {SENHA_MINIMA} caracteres, com letra, número e especial): ")
        problema = _validar_senha(senha)
        if problema:
            print(f"  {problema}. Tente de novo.")
            continue
        if getpass.getpass("Confirme a senha: ") != senha:
            print("  As senhas não conferem. Tente de novo.")
            continue
        return senha


def main() -> None:
    inicializar()
    try:
        senha = _pedir_senha()
    except (KeyboardInterrupt, EOFError):
        sys.exit("\nCancelado — nada foi alterado.")

    conn = connect()
    upsert = "INSERT INTO config (chave, valor) VALUES (?, ?) ON CONFLICT(chave) DO UPDATE SET valor = excluded.valor"
    conn.execute(upsert, ("senha_hash", PasswordHasher().hash(senha)))

    if input("Ativar 2FA (TOTP)? [S/n] ").strip().lower() != "n":
        secret = pyotp.random_base32()
        totp_segredo.gravar(conn, secret)
        totp_segredo.apagar(conn, pendente=True)  # ativação antiga em andamento não vale para o 2FA novo
        uri = pyotp.totp.TOTP(secret).provisioning_uri(name="dono", issuer_name="FinControl")
        print("\nAdicione ao seu app autenticador (Google Authenticator, 1Password etc.):")
        print(f"  {uri}")
        print(f"  (secret manual: {secret})")
    else:
        totp_segredo.apagar(conn)
        totp_segredo.apagar(conn, pendente=True)
        print("2FA desativado.")

    # Senha/2FA novos invalidam sessões abertas — senão redefinir via SSH
    # deixa o aparelho perdido (ou o ladrão) logado com o refresh antigo.
    _bump_refresh_version(conn)
    conn.commit()
    conn.close()
    print("\nUsuário configurado.")


if __name__ == "__main__":
    main()
