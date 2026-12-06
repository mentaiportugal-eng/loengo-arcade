import uuid

from app.db.store import TimestampedDoc


class GameRating(TimestampedDoc):
    """Avaliação de 1 a 5 de um jogador a um jogo (uma por jogador e jogo, alterável).

    Os totais ficam desnormalizados em games.rating_count/rating_total, atualizados na mesma
    transação, para o catálogo não ter de agregar a cada listagem.
    """

    collection = "game_ratings"

    user_id: uuid.UUID
    game_id: uuid.UUID
    score: int

    def unique_keys(self) -> dict[str, str]:
        return {"user_game": f"{self.user_id}|{self.game_id}"}
