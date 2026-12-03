"""Regras de domínio: salas, política de uso e disponibilidade.

As mensagens de erro são a fonte única de verdade do enunciado: o validador
exige o texto exato.
"""

import json
from datetime import datetime, time, timedelta, timezone
from functools import cache

from config import settings
from mcp.server.mcpserver.exceptions import ToolError

FUSO = timezone(timedelta(hours=-3))  # horário de São Paulo, como na política
JANELA_INICIO = time(8, 0)
JANELA_FIM = time(20, 0)
DURACAO_MAXIMA = timedelta(hours=2)

ERRO_JANELA = "Fora da janela de uso: a politica permite reservas entre 08:00 e 20:00"
ERRO_DURACAO = "Duracao acima do limite: a politica permite no maximo 2 horas"
ERRO_INTERVALO = "Intervalo invalido: fim deve ser posterior a inicio"
ERRO_OCUPADO = "Sala ocupada no intervalo"
# Conflito sem nenhuma sala livre para oferecer na elicitation.
ERRO_SEM_ALTERNATIVA = "Sem alternativas disponiveis no intervalo"


@cache
def carregar_salas() -> list[dict]:
    """Salas de dados/ (somente leitura), lidas uma única vez."""
    return json.loads(settings.salas_arquivo.read_text(encoding="utf-8"))


_reservas: list[dict] = json.loads(
    settings.reservas_arquivo.read_text(encoding="utf-8")
)


def versao_politica() -> str:
    """Valor da primeira linha de politica-de-uso.md (`versao: AAAA-MM-DD`)."""
    primeira = settings.politica_arquivo.read_text(encoding="utf-8").splitlines()[0]
    return primeira.split(":", 1)[1].strip()


def criar_reserva(sala: str, inicio: str, fim: str, responsavel: str) -> dict:
    """Valida, checa conflito e grava em memória."""
    ini, f = validar_pedido(sala, inicio, fim)
    if conflitos(sala, ini, f):
        raise ToolError(ERRO_OCUPADO)
    proximo = max((int(r["id"].split("-")[1]) for r in _reservas), default=0) + 1
    reserva = {
        "id": f"res-{proximo:04d}",
        "sala": sala,
        "inicio": inicio,
        "fim": fim,
        "responsavel": responsavel,
    }
    _reservas.append(reserva)
    return reserva


def alternativas(sala: str, ini: datetime, fim: datetime) -> list[str]:
    salas = carregar_salas()
    capacidade = next(s["capacidade"] for s in salas if s["id"] == sala)
    livres = [
        s
        for s in salas
        if s["id"] != sala
        and s["capacidade"] >= capacidade
        and not conflitos(s["id"], ini, fim)
    ]
    livres.sort(key=lambda s: (s["capacidade"], s["id"]))
    return [s["id"] for s in livres[:3]]


def alternativas_para(sala: str, inicio: str, fim: str) -> list[str] | None:
    """None se a sala está livre; senão as alternativas livres.

    Levanta ToolError (ERRO_SEM_ALTERNATIVA) se ocupada e sem nenhuma alternativa.
    """
    ini, f = validar_pedido(sala, inicio, fim)
    if not conflitos(sala, ini, f):
        return None
    opcoes = alternativas(sala, ini, f)
    if not opcoes:
        raise ToolError(ERRO_SEM_ALTERNATIVA)
    return opcoes


def _parse(valor: str) -> datetime:
    try:
        dt = datetime.fromisoformat(valor)
    except ValueError:
        raise ToolError(ERRO_INTERVALO) from None
    return dt if dt.tzinfo else dt.replace(tzinfo=FUSO)


def validar_pedido(sala: str, inicio: str, fim: str) -> tuple[datetime, datetime]:
    """Aplica sala e política, nesta ordem. Levanta ToolError com a mensagem exata."""
    if sala not in {s["id"] for s in carregar_salas()}:
        raise ToolError(f"Sala inexistente: {sala}")

    ini, f = _parse(inicio), _parse(fim)
    if f <= ini:
        raise ToolError(ERRO_INTERVALO)

    ini_local, fim_local = ini.astimezone(FUSO), f.astimezone(FUSO)
    dentro = (
        ini_local.date() == fim_local.date()
        and ini_local.time() >= JANELA_INICIO
        and fim_local.time() <= JANELA_FIM
    )
    if not dentro:
        raise ToolError(ERRO_JANELA)

    if f - ini > DURACAO_MAXIMA:
        raise ToolError(ERRO_DURACAO)
    return ini, f


def conflitos(sala: str, ini: datetime, fim: datetime) -> list[dict]:
    """Reservas da sala que se sobrepõem a [ini, fim); encostar nas pontas não conflita."""
    return [
        r
        for r in _reservas
        if r["sala"] == sala
        and datetime.fromisoformat(r["inicio"]) < fim
        and datetime.fromisoformat(r["fim"]) > ini
    ]
