"""Carregamento em lote das relações entre documentos (o Firestore não tem joins).

Cada função lê os documentos relacionados com o menor número de pedidos possível e liga-os
aos documentos pai (game.releases, game.studio, release.current_build, release.beta_build).
"""

from collections.abc import Iterable

from app.db.models import Game, GameBuild, PlatformRelease, Studio
from app.db.store import Store


async def load_studios(store: Store, games: Iterable[Game]) -> None:
    games = list(games)
    studios = await store.get_many(Studio, {g.studio_id for g in games})
    for game in games:
        game._studio = studios.get(game.studio_id)


async def load_builds(store: Store, releases: Iterable[PlatformRelease]) -> None:
    releases = list(releases)
    ids = {r.current_build_id for r in releases} | {r.beta_build_id for r in releases}
    builds = await store.get_many(GameBuild, ids)
    for release in releases:
        release.set_builds(
            builds.get(release.current_build_id) if release.current_build_id else None,
            builds.get(release.beta_build_id) if release.beta_build_id else None,
        )


async def load_releases(
    store: Store, games: Iterable[Game], *, with_builds: bool = False
) -> list[PlatformRelease]:
    games = list(games)
    releases = (
        await store.query(PlatformRelease).where("game_id", "in", [g.id for g in games]).all()
    )
    by_game: dict[object, list[PlatformRelease]] = {g.id: [] for g in games}
    for release in releases:
        by_game.setdefault(release.game_id, []).append(release)
    for game in games:
        game._releases = by_game[game.id]
    if with_builds:
        await load_builds(store, releases)
    return releases


async def load_game(store: Store, game: Game, *, with_builds: bool = False) -> Game:
    await load_studios(store, [game])
    await load_releases(store, [game], with_builds=with_builds)
    return game
