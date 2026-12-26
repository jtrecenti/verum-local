"""As tabelas."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    DateTime,
    ForeignKey,
    Index,
    MetaData,
    String,
    Text,
    TypeDecorator,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def agora() -> datetime:
    return datetime.now(UTC)


def novo_id() -> str:
    """Id aleatório para documentos: a pasta do PDF leva esse nome, e um número
    sequencial voltaria a ser usado depois de restaurar uma cópia antiga do banco."""
    return uuid.uuid4().hex[:12]


class DataUTC(TypeDecorator):
    """O SQLite devolve data sem fuso; aqui toda data entra e sai em UTC."""

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, v: datetime | None, dialect: Any) -> datetime | None:
        return v.astimezone(UTC).replace(tzinfo=None) if v else None

    def process_result_value(self, v: datetime | None, dialect: Any) -> datetime | None:
        return v.replace(tzinfo=UTC) if v else None


class Base(DeclarativeBase):
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(column_0_label)s",
            "uq": "uq_%(table_name)s_%(column_0_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s",
            "pk": "pk_%(table_name)s",
        }
    )
    type_annotation_map = {datetime: DataUTC, dict[str, Any]: JSON, list[str]: JSON}


class Tema(Base):
    """Um projeto: um tipo de documento e o dicionário para lê-lo."""

    __tablename__ = "temas"
    id: Mapped[int] = mapped_column(primary_key=True)
    nome: Mapped[str] = mapped_column(String(120), unique=True)
    descricao: Mapped[str] = mapped_column(Text, default="")
    criado_em: Mapped[datetime] = mapped_column(default=agora)


class Dicionario(Base):
    """Uma versão do dicionário. Nunca é alterada: mudar o dicionário cria outra."""

    __tablename__ = "dicionarios"
    __table_args__ = (UniqueConstraint("tema_id", "numero"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    tema_id: Mapped[int] = mapped_column(ForeignKey("temas.id", ondelete="CASCADE"))
    numero: Mapped[int]
    esquema: Mapped[dict[str, Any]]
    nota: Mapped[str] = mapped_column(Text, default="")
    ativo: Mapped[bool] = mapped_column(default=False)
    criado_em: Mapped[datetime] = mapped_column(default=agora)


class Documento(Base):
    __tablename__ = "documentos"
    __table_args__ = (UniqueConstraint("tema_id", "sha256"),)
    id: Mapped[str] = mapped_column(String(12), primary_key=True, default=novo_id)
    tema_id: Mapped[int] = mapped_column(ForeignKey("temas.id", ondelete="CASCADE"))
    nome: Mapped[str] = mapped_column(String(300))
    sha256: Mapped[str] = mapped_column(String(64))
    tamanho: Mapped[int]
    paginas: Mapped[int] = mapped_column(default=0)
    situacao_texto: Mapped[str] = mapped_column(String(12), default="aguardando")
    """aguardando, lendo, pronto ou erro"""
    origem_texto: Mapped[str] = mapped_column(String(10), default="")
    """nativo (já vinha no PDF), ocr, misto, ocr_alheio (digitalizado que já trazia texto
    de outro programa) ou sem_ocr (há página que é só imagem e não foi lida)"""
    caracteres: Mapped[int] = mapped_column(default=0)
    erro_texto: Mapped[str] = mapped_column(Text, default="")
    criado_em: Mapped[datetime] = mapped_column(default=agora)
    tema: Mapped[Tema] = relationship()


class Lote(Base):
    """Um clique em "Extrair": N documentos com o mesmo dicionário e modelo."""

    __tablename__ = "lotes"
    id: Mapped[int] = mapped_column(primary_key=True)
    tema_id: Mapped[int] = mapped_column(ForeignKey("temas.id", ondelete="CASCADE"))
    dicionario_id: Mapped[int] = mapped_column(ForeignKey("dicionarios.id", ondelete="CASCADE"))
    provedor: Mapped[str] = mapped_column(String(20))
    modelo: Mapped[str] = mapped_column(String(120))
    esforco: Mapped[str] = mapped_column(String(10), default="")
    envio: Mapped[str] = mapped_column(String(14), default="texto", server_default="texto")
    """texto, digitalizados ou original: ver ``extrair.vai_original``"""
    interrompido: Mapped[str] = mapped_column(Text, default="")
    """Por que o lote parou antes do fim. Vazio: não parou."""
    criado_em: Mapped[datetime] = mapped_column(default=agora)
    dicionario: Mapped[Dicionario] = relationship()


class Tarefa(Base):
    """Trabalho na fila. Fica no banco para sobreviver a desligar o computador."""

    __tablename__ = "tarefas"
    __table_args__ = (Index("ix_tarefas_fila", "tipo", "estado", "tentar_apos"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    tipo: Mapped[str] = mapped_column(String(10))
    """texto ou extracao"""
    estado: Mapped[str] = mapped_column(String(10), default="pendente")
    """pendente, rodando, feita, erro ou cancelada"""
    documento_id: Mapped[str] = mapped_column(ForeignKey("documentos.id", ondelete="CASCADE"), index=True)
    lote_id: Mapped[int | None] = mapped_column(ForeignKey("lotes.id", ondelete="CASCADE"), index=True)
    forcar_ocr: Mapped[bool] = mapped_column(default=False)
    tentativas: Mapped[int] = mapped_column(default=0)
    tentar_apos: Mapped[datetime] = mapped_column(default=agora)
    erro: Mapped[str] = mapped_column(Text, default="")
    criado_em: Mapped[datetime] = mapped_column(default=agora)
    iniciado_em: Mapped[datetime | None]
    terminado_em: Mapped[datetime | None]
    lote: Mapped[Lote | None] = relationship()
    documento: Mapped[Documento] = relationship()


class Extracao(Base):
    __tablename__ = "extracoes"
    __table_args__ = (Index("ix_extracoes_documento", "documento_id", "id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    documento_id: Mapped[str] = mapped_column(ForeignKey("documentos.id", ondelete="CASCADE"))
    dicionario_id: Mapped[int] = mapped_column(ForeignKey("dicionarios.id", ondelete="CASCADE"), index=True)
    provedor: Mapped[str] = mapped_column(String(20))
    modelo: Mapped[str] = mapped_column(String(120))
    enviado: Mapped[str] = mapped_column(String(10), default="texto", server_default="texto")
    """texto ou original (o PDF)"""
    saida: Mapped[dict[str, Any]]
    avisos: Mapped[list[str]] = mapped_column(default=list)
    total_variaveis: Mapped[int] = mapped_column(default=0)
    leituras: Mapped[int] = mapped_column(default=1)
    tokens_entrada: Mapped[int] = mapped_column(default=0)
    tokens_saida: Mapped[int] = mapped_column(default=0)
    custo_usd: Mapped[float | None]
    """Nulo quando não se sabe o preço do modelo. Nunca zero nesse caso."""
    caracteres_usados: Mapped[int] = mapped_column(default=0)
    caracteres_totais: Mapped[int] = mapped_column(default=0)
    segundos: Mapped[float] = mapped_column(default=0)
    criado_em: Mapped[datetime] = mapped_column(default=agora, index=True)
    documento: Mapped[Documento] = relationship()
    dicionario: Mapped[Dicionario] = relationship()
    avaliacoes: Mapped[list[Avaliacao]] = relationship(
        cascade="all, delete-orphan", passive_deletes=True
    )


class Avaliacao(Base):
    """O julgamento humano sobre uma variável de uma extração."""

    __tablename__ = "avaliacoes"
    extracao_id: Mapped[int] = mapped_column(
        ForeignKey("extracoes.id", ondelete="CASCADE"), primary_key=True
    )
    caminho: Mapped[str] = mapped_column(String(400), primary_key=True)
    chave: Mapped[str] = mapped_column(String(400), index=True)
    resultado: Mapped[str] = mapped_column(String(10))
    """correto, parcial ou incorreto"""
    tem_correcao: Mapped[bool] = mapped_column(default=False)
    valor_corrigido: Mapped[Any] = mapped_column(JSON, nullable=True)
    nota: Mapped[str] = mapped_column(Text, default="")
    derivada: Mapped[bool] = mapped_column(default=False)
    """Veio de uma revisão anterior do mesmo documento, e não de um clique agora."""
    criado_em: Mapped[datetime] = mapped_column(default=agora, onupdate=agora)


class Regra(Base):
    """Conferência automática sobre os dados extraídos."""

    __tablename__ = "regras"
    id: Mapped[int] = mapped_column(primary_key=True)
    tema_id: Mapped[int] = mapped_column(ForeignKey("temas.id", ondelete="CASCADE"), index=True)
    nome: Mapped[str] = mapped_column(String(160))
    descricao: Mapped[str] = mapped_column(Text, default="")
    codigo: Mapped[str] = mapped_column(Text)
    ativa: Mapped[bool] = mapped_column(default=True)
    criado_em: Mapped[datetime] = mapped_column(default=agora)


class Gasto(Base):
    """Uma resposta paga. Sem ligação com as outras tabelas: excluir não devolve dinheiro."""

    __tablename__ = "gastos"

    id: Mapped[int] = mapped_column(primary_key=True)
    criado_em: Mapped[datetime] = mapped_column(default=agora, index=True)
    provedor: Mapped[str] = mapped_column(String(20))
    modelo: Mapped[str] = mapped_column(String(120))
    uso: Mapped[str] = mapped_column(String(20))
    """extracao, dicionario ou regra"""
    tokens_entrada: Mapped[int]
    tokens_saida: Mapped[int]
    custo_usd: Mapped[float | None]


class Preferencia(Base):
    __tablename__ = "preferencias"
    nome: Mapped[str] = mapped_column(String(60), primary_key=True)
    valor: Mapped[Any] = mapped_column(JSON)
