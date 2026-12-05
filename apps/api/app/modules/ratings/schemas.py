from typing import Literal

from pydantic import BaseModel, Field

# Abaixo disto a média engana (uma nota decide tudo): mostra-se só a contagem.
MIN_RATINGS_FOR_AVERAGE = 3

CannotRateReason = Literal["not_played", "own_game"]


class RatingSummary(BaseModel):
    count: int
    # Média com 1 casa decimal; null com menos de MIN_RATINGS_FOR_AVERAGE avaliações.
    average: float | None


class MyRatingOut(BaseModel):
    summary: RatingSummary
    # A minha nota (1 a 5), ou null se ainda não avaliei.
    score: int | None
    can_rate: bool
    # Porque não posso avaliar (null quando posso).
    reason: CannotRateReason | None


class RatingIn(BaseModel):
    score: int = Field(ge=1, le=5, strict=True)


def summarize(count: int, total: int) -> RatingSummary:
    average = round(total / count, 1) if count >= MIN_RATINGS_FOR_AVERAGE else None
    return RatingSummary(count=count, average=average)
