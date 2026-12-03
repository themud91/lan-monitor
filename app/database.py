# Defi: creer le moteur SQLite et la fabrique de sessions.
# https://docs.sqlalchemy.org/en/20/orm/quickstart.html
import os

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker


class Base(DeclarativeBase):
    # Clase base de todas las tablas. Los modelos de models.py heredan de ella.
    pass


def createDatabase(dbPath: str) -> tuple[Engine, sessionmaker]:
    # Crea el archivo SQLite, las tablas y la fabrica de sesiones.
    # Se importan los modelos aqui para que Base.metadata conozca todas las tablas.
    from app import models  # noqa: F401

    # Se crea la carpeta del archivo (por ejemplo data/) si no existe.
    directory = os.path.dirname(dbPath)
    if directory:
        os.makedirs(directory, exist_ok=True)

    # https://docs.sqlalchemy.org/en/20/core/engines.html#sqlalchemy.create_engine
    # check_same_thread=False: las sesiones se usan desde hilos distintos (uno a la vez).
    engine = create_engine(f"sqlite:///{dbPath}", connect_args={"check_same_thread": False})

    # https://docs.sqlalchemy.org/en/20/core/metadata.html#sqlalchemy.schema.MetaData.create_all
    # .create_all: crea las tablas que aun no existen.
    Base.metadata.create_all(engine)

    # https://docs.sqlalchemy.org/en/20/orm/session_api.html#sqlalchemy.orm.sessionmaker
    # expire_on_commit=False: los objetos siguen siendo legibles despues del commit.
    return engine, sessionmaker(engine, expire_on_commit=False)
