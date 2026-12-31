"""Rank permitted contract passages by BM25 and semantic similarity."""

import re
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from math import log1p, sumprod
from uuid import UUID

from pydantic import Field
from sqlalchemy import select

from app.api.schemas.chat import Source
from app.api.schemas.common import Input, Nonblank
from app.core.contract import DocumentStatus, Permission
from app.core.tenant import TenantContext
from app.db.session import Database
from app.llm.client import DocumentEmbedder, LlmUnavailable
from app.models import Document, DocumentChunk
from app.rag.indexing import identifiers, normalize_search_text

WORD = re.compile(r"[^\W_]+(?:-[^\W_]+)*")
ARABIC_WORD = re.compile(r"[\u0621-\u064a]+")
STOP_WORDS = frozenset(
    "ايه كام من في علي عن هو هي ده دي هل او و عقد العقد بند البند شركه شركة the a of in".split()
)
SHORTLIST_SIZE = 8
MIN_SEMANTIC_SIMILARITY = 0.30
RRF_WINDOW = 60
BM25_K = 1.2
BM25_B = 0.75


class SearchDocuments(Input):
    query: Nonblank = Field(max_length=500)


@dataclass(frozen=True)
class CandidatePassage:
    chunk: DocumentChunk
    filename: str

    def source(self) -> Source:
        return Source(
            type="document",
            id=self.chunk.id,
            document_id=self.chunk.document_id,
            ref=self.filename,
            snapshot={
                "page": self.chunk.page,
                "section": self.chunk.section,
                "passage": self.chunk.passage,
            },
        )


class ContractSearch:
    def __init__(self, database: Database, embedder: DocumentEmbedder | None):
        self.database = database
        self.embedder = embedder

    def find(
        self, context: TenantContext, query: str, question: str, *, deadline: float | None
    ) -> list[Source]:
        if not {Permission.ASK, Permission.VIEW}.issubset(context.permissions):
            return []
        codes = identifiers(question) or identifiers(query)
        with self.database.tenant(context.tenant_id) as session:
            rows = session.execute(
                select(DocumentChunk, Document.filename)
                .join(
                    Document,
                    (Document.tenant_id == DocumentChunk.tenant_id)
                    & (Document.id == DocumentChunk.document_id),
                )
                .where(
                    DocumentChunk.tenant_id == context.tenant_id,
                    Document.status == DocumentStatus.INDEXED,
                )
                .order_by(DocumentChunk.document_id, DocumentChunk.position)
            ).all()
        candidates = [
            CandidatePassage(chunk, filename)
            for chunk, filename in rows
            if not codes or codes.issubset(identifiers(f"{chunk.search_context} {chunk.passage}"))
        ]
        if not candidates:
            return []
        lexical = lexical_ranking(candidates, query, codes)
        try:
            semantic = self._semantic_ranking(candidates, query, deadline=deadline)
        except LlmUnavailable:
            if not lexical:
                raise
            semantic = []
        return [candidates[index].source() for index in fuse(lexical, semantic)]

    def is_current(self, context: TenantContext, document_id: UUID) -> bool:
        with self.database.tenant(context.tenant_id) as session:
            return (
                session.scalar(
                    select(Document.id).where(
                        Document.id == document_id, Document.status == DocumentStatus.INDEXED
                    )
                )
                is not None
            )

    def _semantic_ranking(
        self, candidates: list[CandidatePassage], query: str, *, deadline: float | None
    ) -> list[int]:
        if not self.embedder:
            return []
        vectors = [
            (index, candidate.chunk.embedding)
            for index, candidate in enumerate(candidates)
            if candidate.chunk.embedding is not None
            and candidate.chunk.embedding_model == self.embedder.embedding_model
        ]
        if not vectors:
            return []
        [query_vector] = self.embedder.embed([query], "RETRIEVAL_QUERY", deadline=deadline)
        scores = ((index, sumprod(query_vector, vector)) for index, vector in vectors)
        return ranked((index, score) for index, score in scores if score >= MIN_SEMANTIC_SIMILARITY)


def lexical_ranking(candidates: list[CandidatePassage], query: str, codes: set[str]) -> list[int]:
    terms = (set(tokens(query)) - STOP_WORDS) | codes
    if not terms:
        return []
    corpus = [
        Counter(tokens(f"{candidate.chunk.search_context}\n{candidate.chunk.passage}"))
        for candidate in candidates
    ]
    average = sum(words.total() for words in corpus) / len(corpus)
    scores: Counter[int] = Counter()
    for term in terms:
        matches = [(index, words[term]) for index, words in enumerate(corpus) if words[term]]
        weight = log1p((len(corpus) - len(matches) + 0.5) / (len(matches) + 0.5))
        for index, frequency in matches:
            length = corpus[index].total() / average
            saturation = BM25_K * (1 - BM25_B + BM25_B * length)
            scores[index] += weight * (frequency * (BM25_K + 1)) / (frequency + saturation)
    return ranked(scores.items())


def tokens(text: str) -> list[str]:
    return [normalize_term(term) for term in WORD.findall(normalize_search_text(text))]


def normalize_term(term: str) -> str:
    if ARABIC_WORD.fullmatch(term):
        for prefix in ("بال", "لل", "ال"):
            if len(term) >= len(prefix) + 3 and term.startswith(prefix):
                return term[len(prefix) :]
    return term


def ranked(scores: Iterable[tuple[int, float]]) -> list[int]:
    return [
        index
        for index, _ in sorted(scores, key=lambda entry: (-entry[1], entry[0]))[:SHORTLIST_SIZE]
    ]


def fuse(lexical: list[int], semantic: list[int]) -> list[int]:
    scores: Counter[int] = Counter()
    for ranking in (lexical, semantic):
        for rank, index in enumerate(ranking, 1):
            scores[index] += 1 / (RRF_WINDOW + rank)
    return ranked(scores.items())
