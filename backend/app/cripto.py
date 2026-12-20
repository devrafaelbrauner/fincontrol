"""Criptografia da chave do OpenRouter (Fernet).

A master key vive em variável de ambiente (FINCONTROL_FERNET_KEY), fora do repo e
do banco. Para dev, se não estiver setada, deriva-se de FINCONTROL_SECRET_KEY —
assim o app roda localmente sem configuração extra, mas produção deve definir uma
chave própria e estável (trocá-la torna as chaves já salvas ilegíveis).

A chave sai do retrato de `segredos`, tirado pelo boot, e por isso sobrevive à
limpeza do `os.environ` que o app desktop/Android faz antes de servir (para nenhum
processo filho, ex.: `os.startfile` do /abrir, herdar os segredos).
"""

import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken

from . import segredos


def _master_key(explicita: str | None, secret: str) -> bytes:
    if explicita:
        return explicita.encode()
    # Deriva uma chave Fernet válida (32 bytes url-safe base64) do SECRET_KEY.
    return base64.urlsafe_b64encode(hashlib.sha256(secret.encode()).digest())


def chave_mestra() -> bytes:
    """Deriva do retrato; a recusa de valores inseguros é do boot, não daqui."""
    s = segredos.atual()
    return _master_key(s.chave_fernet, s.secret_key)


def _fernet() -> Fernet:
    return Fernet(chave_mestra())


def criptografar(valor: str) -> str:
    return _fernet().encrypt(valor.encode()).decode()


def descriptografar(valor_enc: str) -> str | None:
    try:
        return _fernet().decrypt(valor_enc.encode()).decode()
    except InvalidToken:
        return None
