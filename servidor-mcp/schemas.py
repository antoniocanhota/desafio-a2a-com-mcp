from typing import Literal

from pydantic import BaseModel, Field, create_model

MENSAGEM_OCUPADA = (
    "A sala pedida esta ocupada nesse intervalo. Escolha uma alternativa."
)


class EscolhaDeSala(BaseModel):
    """Resposta da elicitation. O schema enviado ao cliente restringe `sala` (ver abaixo)."""

    sala: str


def escolha_de_sala(alternativas: list[str]) -> type[EscolhaDeSala]:
    """Schema da elicitation: `sala` restrita (enum) às alternativas livres."""
    return create_model(
        "EscolhaDeSala",
        __base__=EscolhaDeSala,
        sala=(
            Literal[tuple(alternativas)],  # type: ignore[valid-type]
            Field(title="Sala", description="Sala alternativa escolhida"),
        ),
    )


class SalaOut(BaseModel):
    id: str
    nome: str
    capacidade: int
    recursos: list[str]


class ListaDeSalas(BaseModel):
    salas: list[SalaOut]


class ConflitoOut(BaseModel):
    id: str
    inicio: str
    fim: str
    responsavel: str


class Disponibilidade(BaseModel):
    sala: str
    livre: bool
    conflitos: list[ConflitoOut]


class ReservaOut(BaseModel):
    reserva: str | None
    reservado: bool
    sala: str | None
    inicio: str | None
    fim: str | None
    responsavel: str | None
    politica: str | None
    motivo: str | None

    @classmethod
    def de(cls, reserva: dict, politica: str) -> "ReservaOut":
        return cls(
            reserva=reserva["id"],
            reservado=True,
            sala=reserva["sala"],
            inicio=reserva["inicio"],
            fim=reserva["fim"],
            responsavel=reserva["responsavel"],
            politica=politica,
            motivo=None,
        )

    @classmethod
    def recusada(cls) -> "ReservaOut":
        return cls(
            reserva=None,
            reservado=False,
            sala=None,
            inicio=None,
            fim=None,
            responsavel=None,
            politica=None,
            motivo="recusado",
        )
