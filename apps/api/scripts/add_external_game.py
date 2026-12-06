"""Publica (ou atualiza) um jogo Web alojado fora do Loengo: o botão "Jogar" abre o site do jogo.

Cria, se faltarem, a conta do dono (sem palavra-passe: entra com Google pelo mesmo email), o
estúdio e o jogo, com uma versão Web externa ativa. Corre outra vez com os mesmos slugs para
atualizar os textos. Pensado para o arranque, antes de os estúdios usarem o portal.

Uso (contra produção, com as credenciais da Google Cloud de quem corre):
  LOENGO_FIREBASE_PROJECT_ID=loengo-prod LOENGO_FIRESTORE_EMULATOR_HOST= \\
  GOOGLE_CLOUD_QUOTA_PROJECT=loengo-prod \\
  uv run python -m scripts.add_external_game --owner-email eu@exemplo.ao \\
    --studio-name "Ehancy" --studio-slug ehancy --slug girabola-94 --title "Girabola 94" \\
    --url https://ehancy.com/girabola94/dist/ --short "..." --genre futebol --publish
"""

import argparse
import asyncio
from datetime import UTC, datetime

from app.db.enums import GameStatus, OperatingSystem, Platform, ReleaseStatus, UserRole
from app.db.models import Game, PlatformRelease, Studio, User
from app.db.store import Store, get_client
from app.modules.auth.service import normalize_email
from app.modules.social.service import notify_new_game


async def add_external_game(args: argparse.Namespace) -> list[str]:
    log: list[str] = []
    session = Store(get_client())

    email = normalize_email(args.owner_email)
    owner = await session.query(User).eq(email=email).first()
    if owner is None:
        owner = User(email=email, display_name=args.owner_name or email.split("@", 1)[0])
        session.add(owner)
        log.append(f"conta criada: {email} (entra com Google)")
    if owner.role == UserRole.PLAYER:
        owner.role = UserRole.DEVELOPER
        log.append(f"{email}: papel developer")
    if args.admin and owner.role != UserRole.ADMIN:
        owner.role = UserRole.ADMIN
        log.append(f"{email}: papel admin")

    studio = await session.query(Studio).eq(slug=args.studio_slug).first()
    if studio is None:
        studio = Studio(name=args.studio_name, slug=args.studio_slug, owner_id=owner.id)
        session.add(studio)
        log.append(f"estúdio criado: {args.studio_name}")
    elif studio.owner_id != owner.id:
        raise SystemExit(f"o estúdio {args.studio_slug} pertence a outra conta")

    game = await session.query(Game).eq(slug=args.slug).first()
    if game is None:
        game = Game(studio_id=studio.id, slug=args.slug, title=args.title)
        session.add(game)
        log.append(f"jogo criado: {args.title}")
    elif game.studio_id != studio.id:
        raise SystemExit(f"o jogo {args.slug} pertence a outro estúdio")
    game.title = args.title
    game.short_description = args.short
    game.description = args.description or args.short
    game.genres = args.genre or []
    game.tags = args.tag or []
    game.age_rating = args.age_rating
    game.cover_url = args.cover_url
    first_publish = False
    if args.publish and game.status != GameStatus.PUBLISHED:
        first_publish = game.published_at is None
        game.status = GameStatus.PUBLISHED
        game.published_at = game.published_at or datetime.now(UTC)
        log.append("jogo publicado")

    release = await (
        session.query(PlatformRelease)
        .eq(game_id=game.id, platform=Platform.WEB, os=OperatingSystem.ANY)
        .first()
    )
    if release is None:
        release = PlatformRelease(
            game_id=game.id, platform=Platform.WEB, os=OperatingSystem.ANY, store_url=args.url
        )
        session.add(release)
        log.append(f"versão Web externa: {args.url}")
    release.store_url = args.url
    release.status = ReleaseStatus.ACTIVE

    await session.commit()
    if first_publish:
        sent = await notify_new_game(game.id, session)
        log.append(f"avisos enviados: {sent}")
    return log


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--owner-email", required=True)
    parser.add_argument("--owner-name")
    parser.add_argument("--admin", action="store_true", help="tornar o dono administrador")
    parser.add_argument("--studio-name", required=True)
    parser.add_argument("--studio-slug", required=True)
    parser.add_argument("--slug", required=True)
    parser.add_argument("--title", required=True)
    parser.add_argument("--url", required=True, help="endereço https do jogo")
    parser.add_argument("--short", required=True, help="descrição curta (cartões)")
    parser.add_argument("--description", help="descrição longa (página do jogo)")
    parser.add_argument("--genre", action="append")
    parser.add_argument("--tag", action="append")
    parser.add_argument("--age-rating")
    parser.add_argument("--cover-url")
    parser.add_argument("--publish", action="store_true")
    args = parser.parse_args()
    if not args.url.startswith("https://"):
        raise SystemExit("--url tem de ser https://")

    for line in asyncio.run(add_external_game(args)):
        print(line)


if __name__ == "__main__":
    main()
