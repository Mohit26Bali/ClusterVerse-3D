"""SQLite metadata. Every query for user data is filtered by session id."""

from pathlib import Path
from typing import Any

from sqlalchemy import JSON, Engine, create_engine, delete, func, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker


class Base(DeclarativeBase):
    pass


class SessionRow(Base):
    __tablename__ = "sessions"

    id: Mapped[str] = mapped_column(primary_key=True)
    """SHA-256 of the cookie token; the token itself is never stored."""
    created_at: Mapped[float]


class DatasetRow(Base):
    __tablename__ = "datasets"

    id: Mapped[str] = mapped_column(primary_key=True)
    session_id: Mapped[str] = mapped_column(index=True)
    name: Mapped[str]
    options: Mapped[dict[str, Any]] = mapped_column(JSON)
    size_bytes: Mapped[int]
    n_rows: Mapped[int]
    n_columns: Mapped[int]
    fingerprint: Mapped[str]
    is_sample: Mapped[bool]
    created_at: Mapped[float]
    last_used_at: Mapped[float]


class ExperimentRow(Base):
    __tablename__ = "experiments"

    id: Mapped[str] = mapped_column(primary_key=True)
    session_id: Mapped[str] = mapped_column(index=True)
    name: Mapped[str]
    kind: Mapped[str]
    dataset_name: Mapped[str]
    fingerprint: Mapped[str]
    summary: Mapped[list[Any]] = mapped_column(JSON)
    created_at: Mapped[float]


class Repository:
    def __init__(self, path: Path) -> None:
        self.engine: Engine = create_engine(
            f"sqlite:///{path.as_posix()}", connect_args={"check_same_thread": False}
        )
        Base.metadata.create_all(self.engine)
        self._open: sessionmaker[Session] = sessionmaker(self.engine, expire_on_commit=False)

    def close(self) -> None:
        self.engine.dispose()

    def add(self, row: Base) -> None:
        with self._open.begin() as db:
            db.add(row)

    def session_exists(self, session_id: str) -> bool:
        with self._open() as db:
            return db.get(SessionRow, session_id) is not None

    def delete_session(self, session_id: str) -> None:
        with self._open.begin() as db:
            for model in (DatasetRow, ExperimentRow):
                db.execute(delete(model).where(model.session_id == session_id))
            db.execute(delete(SessionRow).where(SessionRow.id == session_id))

    def dataset(
        self, session_id: str, dataset_id: str, used_at: float | None = None
    ) -> DatasetRow | None:
        with self._open.begin() as db:
            row = db.get(DatasetRow, dataset_id)
            if row is None or row.session_id != session_id:
                return None
            if used_at is not None:
                row.last_used_at = used_at
            return row

    def datasets(self, session_id: str) -> list[DatasetRow]:
        with self._open() as db:
            query = (
                select(DatasetRow)
                .where(DatasetRow.session_id == session_id)
                .order_by(DatasetRow.created_at.desc())
            )
            return list(db.scalars(query))

    def idle_datasets(self, unused_since: float) -> list[DatasetRow]:
        """Across all sessions; used only by the expiry sweep."""
        with self._open() as db:
            query = select(DatasetRow).where(DatasetRow.last_used_at < unused_since)
            return list(db.scalars(query))

    def delete_dataset(self, session_id: str, dataset_id: str) -> None:
        with self._open.begin() as db:
            db.execute(
                delete(DatasetRow).where(
                    DatasetRow.id == dataset_id, DatasetRow.session_id == session_id
                )
            )

    def experiment(self, session_id: str, experiment_id: str) -> ExperimentRow | None:
        with self._open() as db:
            row = db.get(ExperimentRow, experiment_id)
            return row if row is not None and row.session_id == session_id else None

    def experiments(
        self, session_id: str, offset: int = 0, limit: int = 100, fingerprint: str | None = None
    ) -> tuple[list[ExperimentRow], int]:
        with self._open() as db:
            where = [ExperimentRow.session_id == session_id]
            if fingerprint:
                where.append(ExperimentRow.fingerprint == fingerprint)
            total = db.scalar(select(func.count()).select_from(ExperimentRow).where(*where)) or 0
            query = (
                select(ExperimentRow)
                .where(*where)
                .order_by(ExperimentRow.created_at.desc())
                .offset(offset)
                .limit(limit)
            )
            return list(db.scalars(query)), total

    def delete_experiment(self, session_id: str, experiment_id: str) -> None:
        with self._open.begin() as db:
            db.execute(
                delete(ExperimentRow).where(
                    ExperimentRow.id == experiment_id, ExperimentRow.session_id == session_id
                )
            )
