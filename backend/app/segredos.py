"""Retrato imutável dos segredos do processo.

Os segredos (chave de assinatura dos JWT, chave mestra Fernet, token e porta do
modo desktop, chave privada VAPID) saem do `os.environ` UMA vez, quando o boot
chama `carregar()`. Depois disso os módulos leem só o retrato: o app desktop/Android
apaga essas variáveis do ambiente antes de servir (para nenhum processo filho
herdá-las) e o retrato sobrevive a essa limpeza.

Falha fechada: em produção, modo embutido (desktop/android) ou com `FINCONTROL_ENV`
ausente, pedir um segredo sem retrato carregado levanta `RuntimeError` em vez de
recair na chave pública de desenvolvimento — recair nela permitiria forjar JWTs
válidos. Só com `FINCONTROL_ENV=dev` explícito o retrato é carregado sob demanda,
para scripts e REPL funcionarem sem configuração.

Módulo folha: não importa nada de `app`, para `auth` e `cripto` poderem usá-lo
sem ciclo. As mensagens de erro nomeiam as variáveis, nunca os valores.
"""

import os
import threading
from dataclasses import dataclass

SECRET_KEY_DEFAULT = "dev-insecure-troque-em-producao"
ENV_PRODUCAO = ("production", "prod")
MODOS_EMBUTIDOS = ("desktop", "android")
_SECRET_KEY_MIN = 32


@dataclass(frozen=True)
class Segredos:
    secret_key: str
    chave_fernet: str | None
    token_desktop: str | None
    porta_desktop: str | None  # texto cru; a validação de faixa é do boot
    vapid_privada: str | None


_cache: Segredos | None = None
_trava = threading.Lock()


def ambiente() -> str | None:
    """`FINCONTROL_ENV` normalizado (minúsculo, sem espaços); `None` se ausente ou em branco.

    Lê o ambiente na hora da chamada: é seletor de modo, não segredo."""
    return os.environ.get("FINCONTROL_ENV", "").strip().lower() or None


def modo_estrito() -> bool:
    """Ambiente ausente, produção ou modo embutido. Só `FINCONTROL_ENV=dev` (ou outro valor explícito) é frouxo."""
    env = ambiente()
    modo = os.environ.get("FINCONTROL_MODO", "").strip().lower()
    return env is None or env in ENV_PRODUCAO or modo in MODOS_EMBUTIDOS


def carregar() -> Segredos:
    """Tira o retrato do ambiente atual. Não valida valores: isso é do boot."""
    global _cache
    retrato = Segredos(
        secret_key=os.environ.get("FINCONTROL_SECRET_KEY", SECRET_KEY_DEFAULT),
        chave_fernet=os.environ.get("FINCONTROL_FERNET_KEY") or None,
        token_desktop=os.environ.get("FINCONTROL_DESKTOP_TOKEN"),
        porta_desktop=os.environ.get("FINCONTROL_PORTA"),
        vapid_privada=os.environ.get("FINCONTROL_VAPID_PRIVATE"),
    )
    with _trava:
        _cache = retrato
    return retrato


def descartar() -> None:
    """Zera o retrato (a próxima leitura depende do modo: recarrega em dev, falha em estrito)."""
    global _cache
    with _trava:
        _cache = None


def atual() -> Segredos:
    retrato = _cache
    if retrato is not None:
        return retrato
    if modo_estrito():
        raise RuntimeError(
            "Os segredos ainda não foram carregados: o boot precisa chamar "
            "inicializar() antes de qualquer leitura (modo produção/desktop/android)."
        )
    return carregar()


def secret_key() -> str:
    """Chave de assinatura dos JWT; em modo estrito recusa a chave pública ou curta."""
    chave = atual().secret_key
    if modo_estrito() and (chave == SECRET_KEY_DEFAULT or len(chave) < _SECRET_KEY_MIN):
        raise RuntimeError(
            f"FINCONTROL_SECRET_KEY ausente, curta (<{_SECRET_KEY_MIN}) ou igual ao default: "
            "recusando assinar/verificar sessões."
        )
    return chave
