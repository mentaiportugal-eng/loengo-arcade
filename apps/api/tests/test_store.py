"""Camada de dados sobre o Firestore (app.db.store), contra o emulador."""

import asyncio
import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta

import pytest

from app.db.enums import OrderStatus, UserRole
from app.db.models import Order, Studio, User
from app.db.store import NotLoadedError, Store, UniqueViolation, get_client, run_transaction

pytestmark = pytest.mark.usefixtures("db")


def run[T](fn: Callable[[], Awaitable[T]]) -> T:
    return asyncio.run(fn())


def _user(email: str = "a@example.ao") -> User:
    return User(email=email, password_hash="x", display_name="A")


def test_add_get_and_query() -> None:
    async def go() -> None:
        store = Store(get_client())
        user = _user()
        store.add(user)
        await store.commit()

        fresh = Store(get_client())
        loaded = await fresh.get(User, user.id)
        assert loaded is not None and loaded.email == "a@example.ao"
        assert loaded.role == UserRole.PLAYER and isinstance(loaded.id, uuid.UUID)
        assert (
            await fresh.query(User).eq(email="a@example.ao").one() is loaded
        )  # mapa de identidade
        assert await fresh.query(User).eq(email="b@example.ao").first() is None

    run(go)


def test_unique_key_is_enforced_and_freed_on_delete() -> None:
    async def go() -> None:
        store = Store(get_client())
        store.add(_user("Dup@example.ao"))
        await store.commit()

        other = Store(get_client())
        other.add(_user("dup@example.ao"))  # unicidade sem distinguir maiúsculas
        with pytest.raises(UniqueViolation):
            await other.commit()

        first = await other.query(User).one()
        other.rollback()
        other.delete(first)
        await other.commit()
        again = Store(get_client())
        again.add(_user("dup@example.ao"))
        await again.commit()

    run(go)


def test_partial_unique_key_follows_status() -> None:
    """Só uma compra pendente por jogador e jogo; deixa de contar quando muda de estado."""

    async def go() -> None:
        user_id, game_id = uuid.uuid4(), uuid.uuid4()

        def order() -> Order:
            return Order(
                user_id=user_id,
                game_id=game_id,
                amount_minor=100,
                currency="AOA",
                provider="simulated",
                mobile_masked="9•••••456",
            )

        store = Store(get_client())
        first = order()
        store.add(first)
        await store.commit()
        second = Store(get_client())
        second.add(order())
        with pytest.raises(UniqueViolation):
            await second.commit()

        first.status = OrderStatus.FAILED
        await store.commit()
        third = Store(get_client())
        third.add(order())
        await third.commit()

    run(go)


def test_only_changed_fields_are_written_and_updated_at_moves() -> None:
    async def go() -> None:
        store = Store(get_client())
        user = _user()
        store.add(user)
        await store.commit()
        created = user.updated_at

        a, b = Store(get_client()), Store(get_client())
        in_a = await a.get(User, user.id)
        in_b = await b.get(User, user.id)
        assert in_a is not None and in_b is not None
        in_a.display_name = "Nome novo"
        in_b.country = "PT"
        await a.commit()
        await b.commit()  # não apaga o nome escrito por `a`

        final = await Store(get_client()).get(User, user.id)
        assert final is not None
        assert (final.display_name, final.country) == ("Nome novo", "PT")
        assert final.updated_at > created

    run(go)


def test_transaction_serializes_counters() -> None:
    async def go() -> None:
        store = Store(get_client())
        owner = _user()
        studio = Studio(name="S", slug="s", owner_id=owner.id)
        store.add_all([owner, studio])
        await store.commit()

        async def bump(tx: Store) -> None:
            current = await tx.get(Studio, studio.id)
            assert current is not None
            current.name += "+"

        await asyncio.gather(*(run_transaction(get_client(), bump) for _ in range(5)))
        final = await Store(get_client()).get(Studio, studio.id)
        assert final is not None and final.name == "S+++++"

    run(go)


def test_in_filter_beyond_30_values_and_aggregations() -> None:
    async def go() -> None:
        store = Store(get_client())
        users = [_user(f"u{i}@example.ao") for i in range(45)]
        store.add_all(users)
        await store.commit()
        query = Store(get_client()).query(User).where("id", "in", [u.id for u in users])
        assert len(await query.all()) == 45
        assert await query.count() == 45
        assert await Store(get_client()).query(User).where("id", "in", []).all() == []
        since = datetime.now(UTC) - timedelta(minutes=5)
        assert await Store(get_client()).query(User).where("created_at", ">=", since).count() == 45

    run(go)


def test_relations_must_be_loaded() -> None:
    from app.db.models import Game

    game = Game(studio_id=uuid.uuid4(), slug="x", title="X")
    with pytest.raises(NotLoadedError):
        _ = game.releases
