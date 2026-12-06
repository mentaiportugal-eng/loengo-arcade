"""Acesso ao Firestore com uma unidade de trabalho parecida com uma sessão de ORM.

- `Doc`: documento tipado (Pydantic). Cada classe declara a sua coleção.
- `Store`: carrega documentos (mapa de identidade), regista os novos com `add`, os apagados com
  `delete` e, no `commit`, escreve tudo de forma atómica. Só os campos alterados são escritos.
- Unicidade: o Firestore não tem índices únicos. Cada chave única de um documento
  (`Doc.unique_keys`) ocupa um documento em `_unique`, criado com `create` na mesma escrita;
  se já existir, a escrita inteira falha e o `commit` levanta `UniqueViolation`.
- `run_transaction`: o equivalente a SELECT … FOR UPDATE. As leituras ficam na transação e o
  Firestore repete a função se outro pedido alterar o que foi lido.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import random
import uuid
import weakref
from collections.abc import Awaitable, Callable, Iterable, Sequence
from datetime import UTC, date, datetime
from enum import Enum
from typing import Any, ClassVar, Literal, Self, cast

from google.api_core import exceptions as gexc
from google.auth.credentials import AnonymousCredentials
from google.cloud.firestore_v1 import AsyncClient, AsyncTransaction, FieldFilter
from google.cloud.firestore_v1.async_query import AsyncQuery
from google.cloud.firestore_v1.async_transaction import async_transactional
from google.cloud.firestore_v1.base_document import DocumentSnapshot
from google.oauth2 import service_account
from pydantic import BaseModel, ConfigDict, Field

from app.core.config import Settings, get_settings

UNIQUE_COLLECTION = "_unique"
# O Firestore aceita no máximo 30 valores num filtro `in`.
IN_LIMIT = 30
Op = Literal[
    "==", "!=", "<", "<=", ">", ">=", "in", "not-in", "array_contains", "array_contains_any"
]


def utcnow() -> datetime:
    return datetime.now(UTC)


class NotLoadedError(RuntimeError):
    """Relação acedida sem ter sido carregada (ver app.db.loaders)."""


class UniqueViolation(Exception):
    """Uma chave única já está ocupada por outro documento (equivalente a IntegrityError)."""


# --- Documentos ------------------------------------------------------------------------------


class Doc(BaseModel):
    model_config = ConfigDict(extra="ignore", validate_assignment=False)

    collection: ClassVar[str]
    id: uuid.UUID = Field(default_factory=uuid.uuid4)

    def unique_keys(self) -> dict[str, str]:
        """Chaves únicas atuais (nome → valor). Um valor ausente não ocupa a chave."""
        return {}

    def to_firestore(self) -> dict[str, Any]:
        return {name: to_fs(getattr(self, name)) for name in type(self).model_fields}

    @classmethod
    def from_snapshot(cls, snapshot: DocumentSnapshot[Any]) -> Self:
        return cls.model_validate(snapshot.to_dict() or {})


class CreatedDoc(Doc):
    created_at: datetime = Field(default_factory=utcnow)


class TimestampedDoc(CreatedDoc):
    """`updated_at` é atualizado pelo Store sempre que o documento muda."""

    updated_at: datetime = Field(default_factory=utcnow)


def to_fs(value: Any) -> Any:
    """Converte um valor Python para um tipo que o Firestore guarda."""
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=UTC)
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, BaseModel):
        return to_fs(value.model_dump())
    if isinstance(value, dict):
        return {str(k): to_fs(v) for k, v in value.items()}
    if isinstance(value, list | tuple | set | frozenset):
        return [to_fs(v) for v in value]
    return value


def _unique_doc_id(collection: str, name: str, value: str) -> str:
    digest = hashlib.sha256(value.encode()).hexdigest()
    return f"{collection}:{name}:{digest}"


# --- Cliente ---------------------------------------------------------------------------------

# Um cliente por event loop: os canais gRPC assíncronos ficam presos ao loop onde nasceram
# (os testes e os scripts abrem vários loops; em produção há um só).
_clients: weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, AsyncClient] = (
    weakref.WeakKeyDictionary()
)


def make_client(settings: Settings) -> AsyncClient:
    if settings.firestore_emulator_host:
        if settings.env == "prod":
            raise RuntimeError("FIRESTORE_EMULATOR_HOST is not allowed in prod")
        import os

        os.environ["FIRESTORE_EMULATOR_HOST"] = settings.firestore_emulator_host
        return AsyncClient(
            project=settings.firebase_project_id,
            credentials=AnonymousCredentials(),  # type: ignore[no-untyped-call]
            database=settings.firestore_database,
        )
    if settings.gcp_workload_identity_provider and settings.gcp_service_account:
        from app.core.gcp_oidc import workload_identity_credentials

        return AsyncClient(
            project=settings.firebase_project_id,
            credentials=workload_identity_credentials(
                settings.gcp_workload_identity_provider, settings.gcp_service_account
            ),
            database=settings.firestore_database,
        )
    if settings.firebase_service_account:
        info = json.loads(settings.firebase_service_account.get_secret_value())
        credentials = service_account.Credentials.from_service_account_info(info)  # type: ignore[no-untyped-call]
        return AsyncClient(
            project=settings.firebase_project_id or info.get("project_id"),
            credentials=credentials,
            database=settings.firestore_database,
        )
    # Credenciais por omissão do ambiente (gcloud auth application-default login).
    return AsyncClient(project=settings.firebase_project_id, database=settings.firestore_database)


def get_client() -> AsyncClient:
    loop = asyncio.get_running_loop()
    client = _clients.get(loop)
    if client is None:
        client = make_client(get_settings())
        _clients[loop] = client
    return client


# --- Consultas -------------------------------------------------------------------------------


class Query[D: Doc]:
    """Consulta imutável sobre uma coleção; devolve documentos ligados ao Store."""

    def __init__(
        self,
        store: Store,
        model: type[D],
        filters: tuple[tuple[str, Op, Any], ...] = (),
        orders: tuple[tuple[str, bool], ...] = (),
        limit_n: int | None = None,
        offset_n: int | None = None,
    ) -> None:
        self._store = store
        self._model = model
        self._filters = filters
        self._orders = orders
        self._limit = limit_n
        self._offset = offset_n

    def _copy(self, **changes: Any) -> Query[D]:
        args: dict[str, Any] = {
            "filters": self._filters,
            "orders": self._orders,
            "limit_n": self._limit,
            "offset_n": self._offset,
        }
        args.update(changes)
        return Query(self._store, self._model, **args)

    def where(self, field: str, op: Op, value: Any) -> Query[D]:
        return self._copy(filters=(*self._filters, (field, op, value)))

    def eq(self, **fields: Any) -> Query[D]:
        query = self
        for name, value in fields.items():
            query = query.where(name, "==", value)
        return query

    def order_by(self, field: str, *, desc: bool = False) -> Query[D]:
        return self._copy(orders=(*self._orders, (field, desc)))

    def limit(self, n: int) -> Query[D]:
        return self._copy(limit_n=n)

    def offset(self, n: int) -> Query[D]:
        return self._copy(offset_n=n)

    def _build(self, filters: Iterable[tuple[str, Op, Any]]) -> AsyncQuery:
        query: Any = self._store.client.collection(self._model.collection)
        for field, op, value in filters:
            query = query.where(filter=FieldFilter(field, op, to_fs(value)))
        for field, desc in self._orders:
            query = query.order_by(field, direction="DESCENDING" if desc else "ASCENDING")
        if self._offset:
            query = query.offset(self._offset)
        if self._limit is not None:
            query = query.limit(self._limit)
        return cast(AsyncQuery, query)

    def _split_in(self) -> list[tuple[tuple[str, Op, Any], ...]]:
        """Divide um `in` com mais de 30 valores em várias consultas (sem ordem nem limite)."""
        big = [f for f in self._filters if f[1] == "in" and len(f[2]) > IN_LIMIT]
        if not big:
            return [self._filters]
        if len(big) > 1 or self._orders or self._limit is not None or self._offset:
            raise ValueError("`in` com mais de 30 valores só é suportado sem ordem nem limite")
        field, op, values = big[0]
        rest = tuple(f for f in self._filters if f is not big[0])
        values = list(dict.fromkeys(values))
        return [
            (*rest, (field, op, values[i : i + IN_LIMIT])) for i in range(0, len(values), IN_LIMIT)
        ]

    async def all(self) -> list[D]:
        if any(op == "in" and not value for _, op, value in self._filters):
            return []
        docs: list[D] = []
        for filters in self._split_in():
            snapshots = await self._build(filters).get(transaction=self._store.tx)
            docs.extend(self._store._track(self._model, s) for s in snapshots)
        return docs

    async def first(self) -> D | None:
        docs = await self.limit(1).all()
        return docs[0] if docs else None

    async def one(self) -> D:
        doc = await self.first()
        if doc is None:
            raise LookupError(f"{self._model.__name__} não encontrado")
        return doc

    async def exists(self) -> bool:
        return await self.limit(1).count() > 0

    async def count(self) -> int:
        if any(op == "in" and not value for _, op, value in self._filters):
            return 0
        total = 0
        for filters in self._split_in():
            aggregation: Any = self._build(filters).count(alias="n")
            result = await aggregation.get(transaction=self._store.tx)
            total += int(result[0][0].value)
        return total

    async def sum(self, field: str) -> int:
        if any(op == "in" and not value for _, op, value in self._filters):
            return 0
        total = 0
        for filters in self._split_in():
            aggregation: Any = self._build(filters).sum(field, alias="s")
            result = await aggregation.get(transaction=self._store.tx)
            total += int(result[0][0].value or 0)
        return total


# --- Unidade de trabalho ---------------------------------------------------------------------


class Store:
    """Uma unidade de trabalho: um por pedido (ou por transação)."""

    def __init__(self, client: AsyncClient, tx: AsyncTransaction | None = None) -> None:
        self.client = client
        self.tx = tx
        self._identity: dict[tuple[str, str], Doc] = {}
        self._original: dict[tuple[str, str], dict[str, Any]] = {}
        self._new: dict[tuple[str, str], Doc] = {}
        self._deleted: dict[tuple[str, str], Doc] = {}

    # Leitura ---------------------------------------------------------------------------------

    def query[D: Doc](self, model: type[D]) -> Query[D]:
        return Query(self, model)

    async def get[D: Doc](self, model: type[D], doc_id: uuid.UUID | str | None) -> D | None:
        if doc_id is None:
            return None
        key = (model.collection, str(doc_id))
        if key in self._deleted:
            return None
        cached = self._identity.get(key) or self._new.get(key)
        if cached is not None:
            return cast(D, cached)
        ref = self.client.collection(model.collection).document(str(doc_id))
        snapshot = await ref.get(transaction=self.tx)
        if not snapshot.exists:
            return None
        return self._track(model, snapshot)

    async def get_many[D: Doc](
        self, model: type[D], ids: Iterable[uuid.UUID | str | None]
    ) -> dict[uuid.UUID, D]:
        wanted = {str(i) for i in ids if i is not None}
        found: dict[uuid.UUID, D] = {}
        missing: list[str] = []
        for doc_id in wanted:
            key = (model.collection, doc_id)
            cached = self._identity.get(key) or self._new.get(key)
            if cached is not None and key not in self._deleted:
                found[cached.id] = cast(D, cached)
            elif key not in self._deleted:
                missing.append(doc_id)
        if missing:
            refs = [self.client.collection(model.collection).document(i) for i in missing]
            async for snapshot in self.client.get_all(refs, transaction=self.tx):
                if snapshot.exists:
                    doc = self._track(model, snapshot)
                    found[doc.id] = doc
        return found

    def _track[D: Doc](self, model: type[D], snapshot: DocumentSnapshot[Any]) -> D:
        key = (model.collection, snapshot.id)
        existing = self._identity.get(key)
        if existing is not None:
            return cast(D, existing)
        doc = model.from_snapshot(snapshot)
        self._identity[key] = doc
        self._original[key] = doc.to_firestore()
        return doc

    # Escrita ---------------------------------------------------------------------------------

    def add(self, doc: Doc) -> None:
        key = (doc.collection, str(doc.id))
        if key in self._identity:
            return
        self._new[key] = doc

    def add_all(self, docs: Iterable[Doc]) -> None:
        for doc in docs:
            self.add(doc)

    def delete(self, doc: Doc) -> None:
        key = (doc.collection, str(doc.id))
        if key in self._new:
            del self._new[key]
            return
        self._deleted[key] = doc

    def is_new(self, doc: Doc) -> bool:
        return (doc.collection, str(doc.id)) in self._new

    def _writes(self) -> list[tuple[str, Any, dict[str, Any] | None]]:
        """Lista de escritas (create/update/delete, referência, dados), por ordem."""
        writes: list[tuple[str, Any, dict[str, Any] | None]] = []
        unique = self.client.collection(UNIQUE_COLLECTION)

        def claim(doc: Doc, keys: dict[str, str]) -> None:
            for name, value in keys.items():
                ref = unique.document(_unique_doc_id(doc.collection, name, value))
                writes.append(("create", ref, {"owner": str(doc.id), "kind": doc.collection}))

        def free(doc: Doc, keys: dict[str, str]) -> None:
            for name, value in keys.items():
                ref = unique.document(_unique_doc_id(doc.collection, name, value))
                writes.append(("delete", ref, None))

        for key, doc in self._deleted.items():
            free(doc, doc.unique_keys())
            ref = self.client.collection(doc.collection).document(key[1])
            writes.append(("delete", ref, None))

        for key, doc in self._identity.items():
            if key in self._deleted:
                continue
            before = self._original[key]
            after = doc.to_firestore()
            changed = {k: v for k, v in after.items() if before.get(k) != v}
            if not changed:
                continue
            if isinstance(doc, TimestampedDoc) and "updated_at" not in changed:
                doc.updated_at = utcnow()
                changed["updated_at"] = doc.updated_at
            old_keys = type(doc).model_validate(before).unique_keys()
            new_keys = doc.unique_keys()
            free(doc, {n: v for n, v in old_keys.items() if new_keys.get(n) != v})
            claim(doc, {n: v for n, v in new_keys.items() if old_keys.get(n) != v})
            ref = self.client.collection(doc.collection).document(key[1])
            writes.append(("update", ref, changed))

        for key, doc in self._new.items():
            claim(doc, doc.unique_keys())
            ref = self.client.collection(doc.collection).document(key[1])
            writes.append(("create", ref, doc.to_firestore()))
        return writes

    def _settle(self) -> None:
        """Depois de escrever: os documentos novos passam a conhecidos e os apagados saem."""
        for key in self._deleted:
            self._identity.pop(key, None)
            self._original.pop(key, None)
        self._deleted.clear()
        for key, doc in self._new.items():
            self._identity[key] = doc
        self._new.clear()
        for key, doc in self._identity.items():
            self._original[key] = doc.to_firestore()

    @staticmethod
    def _apply(writer: Any, writes: list[tuple[str, Any, dict[str, Any] | None]]) -> None:
        for kind, ref, data in writes:
            if kind == "create":
                writer.create(ref, data)
            elif kind == "update":
                writer.update(ref, data)
            else:
                writer.delete(ref)

    def _write_into(self, writer: Any) -> None:
        self._apply(writer, self._writes())

    async def commit(self) -> None:
        if self.tx is not None:
            # Dentro de uma transação as escritas são enviadas no fim, por run_transaction.
            return
        writes = self._writes()
        if not writes:
            self._settle()
            return
        # Um lote do Firestore aceita até 500 escritas e é atómico.
        if len(writes) > 500:
            raise ValueError("demasiadas escritas num só commit")
        batch = self.client.batch()
        self._apply(batch, writes)
        try:
            await batch.commit()
        except (gexc.AlreadyExists, gexc.Conflict) as exc:
            raise UniqueViolation(str(exc)) from exc
        self._settle()

    def rollback(self) -> None:
        """Descarta as alterações pendentes (documentos carregados voltam ao estado lido)."""
        self._new.clear()
        self._deleted.clear()
        for key, data in self._original.items():
            doc = self._identity[key]
            fresh = type(doc).model_validate(data)
            for name in type(doc).model_fields:
                setattr(doc, name, getattr(fresh, name))

    async def refresh(self, doc: Doc) -> None:
        key = (doc.collection, str(doc.id))
        snapshot = await self.client.collection(doc.collection).document(key[1]).get()
        if snapshot.exists:
            fresh = type(doc).from_snapshot(snapshot)
            for name in type(doc).model_fields:
                setattr(doc, name, getattr(fresh, name))
            self._original[key] = doc.to_firestore()


TX_ATTEMPTS = 8


async def run_transaction[T](client: AsyncClient, fn: Callable[[Store], Awaitable[T]]) -> T:
    """Corre `fn` numa transação do Firestore, repetida se houver conflito.

    Entre tentativas espera um pouco (exponencial, com variação aleatória): sem isso, pedidos
    que disputam o mesmo documento voltam a colidir logo a seguir.
    """

    @async_transactional
    async def body(transaction: AsyncTransaction) -> T:
        store = Store(client, tx=transaction)
        result = await fn(store)
        store._write_into(transaction)
        return result

    for attempt in range(TX_ATTEMPTS):
        try:
            return await body(client.transaction(max_attempts=1))
        except (gexc.AlreadyExists, gexc.Conflict) as exc:
            raise UniqueViolation(str(exc)) from exc
        except (ValueError, gexc.Aborted):
            # ValueError: a biblioteca embrulha o Aborted ao esgotar as tentativas internas.
            if attempt == TX_ATTEMPTS - 1:
                raise
            await asyncio.sleep(random.uniform(0, 0.05 * 2**attempt))  # noqa: S311
    raise AssertionError("inalcançável")


async def get_store() -> Store:
    """Dependência FastAPI: uma unidade de trabalho por pedido."""
    return Store(get_client())


def chunks[T](items: Sequence[T], size: int) -> list[Sequence[T]]:
    return [items[i : i + size] for i in range(0, len(items), size)]
