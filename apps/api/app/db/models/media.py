import uuid
from typing import Literal

from app.db.store import CreatedDoc

ImageKind = Literal["cover", "banner"]


class GameImage(CreatedDoc):
    """Imagem de um jogo (capa ou banner), guardada no próprio Firestore.

    Pequena (a web reduz antes de enviar) e imutável: cada envio cria uma imagem nova com URL
    novo, por isso pode ficar em cache para sempre (CDN e browser).
    """

    collection = "game_images"

    game_id: uuid.UUID
    kind: ImageKind
    content_type: str
    data: bytes
