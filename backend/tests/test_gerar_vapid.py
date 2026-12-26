"""Teste direto de gerar_vapid.py: o par de chaves do Web Push.

O par gerado precisa ser utilizável pelo Web Push de verdade, não só ter o
formato certo: a pública (applicationServerKey) tem de derivar da privada e o
py_vapid tem de conseguir assinar com ela. Nenhum assert interpola a chave
privada na mensagem de falha.
"""

import base64
import re

from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from py_vapid import Vapid

from app import gerar_vapid


def _b64url_dec(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def _gerar(capsys) -> tuple[str, str]:
    gerar_vapid.main()
    saida = capsys.readouterr().out
    publica = re.search(r"^FINCONTROL_VAPID_PUBLIC=(\S+)$", saida, re.M)
    privada = re.search(r"^FINCONTROL_VAPID_PRIVATE=(\S+)$", saida, re.M)
    assert publica and privada, "a saída não trouxe as duas variáveis"
    return publica.group(1), privada.group(1)


def test_imprime_as_duas_variaveis_em_linhas_proprias(capsys):
    gerar_vapid.main()
    linhas = capsys.readouterr().out.strip().splitlines()

    assert len(linhas) == 2
    assert linhas[0].startswith("FINCONTROL_VAPID_PUBLIC=")
    assert linhas[1].startswith("FINCONTROL_VAPID_PRIVATE=")


def test_publica_tem_65_bytes_e_privada_32_em_base64url_sem_padding(capsys):
    publica, privada = _gerar(capsys)

    assert "=" not in publica
    assert "=" not in privada
    pub_bytes = _b64url_dec(publica)
    assert len(pub_bytes) == 65
    assert pub_bytes[0] == 0x04
    assert len(_b64url_dec(privada)) == 32


def test_publica_deriva_da_privada(capsys):
    publica, privada = _gerar(capsys)

    derivada = ec.derive_private_key(int.from_bytes(_b64url_dec(privada), "big"), ec.SECP256R1()).public_key()
    esperado = derivada.public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)

    assert esperado == _b64url_dec(publica)


def test_par_e_aceito_pelo_py_vapid(capsys):
    _, privada = _gerar(capsys)

    v = Vapid.from_string(privada)
    cabecalho = v.sign({"sub": "mailto:teste@example.com", "aud": "https://push.example.com"})

    assert "Authorization" in cabecalho


def test_duas_execucoes_geram_pares_diferentes(capsys):
    primeiro = _gerar(capsys)
    segundo = _gerar(capsys)

    assert primeiro[0] != segundo[0]
    assert primeiro[1] != segundo[1]
