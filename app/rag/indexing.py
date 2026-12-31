"""Extract bounded, page-local contract passages and enrich them for retrieval."""

import re
from dataclasses import dataclass
from io import BytesIO
from textwrap import wrap
from time import monotonic
from unicodedata import normalize

from pypdf import PdfReader
from pypdf.errors import PyPdfError

from app.core.text import normalize_name
from app.llm.client import DocumentEmbedder

MAX_PAGES = 80
MAX_PAGE_TEXT = 24_000
MAX_PASSAGES = 400
MAX_PASSAGE_CHARS = 900
EMBED_BATCH = 16
INDEX_DEADLINE_SECONDS = 90
HEADING = re.compile(r"^(?:البند|المادة|الفصل|القسم)\s|^\d{1,3}[.)،:\-]\s")
REORDERED_HEADING = re.compile(r"^:\s*(.+?)\s*(\d{1,3})\s+(البند|المادة|الفصل|القسم)$")
CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f\u200e\u200f\u202a-\u202e\u2066-\u2069]")
IDENTIFIER = re.compile(r"(?<![\w-])[a-z]+[a-z0-9]*(?:-[a-z0-9]+)+(?![\w-])")
ARABIC_VARIANTS = str.maketrans("یکھ", "يكه")


class NoSearchableText(Exception):
    """The PDF lacks a usable text layer, or exceeds supported indexing bounds."""


@dataclass(frozen=True)
class Passage:
    page: int
    section: str | None
    text: str


@dataclass(frozen=True)
class ContractIndex:
    passages: list[Passage]
    reference: str
    embedding_model: str | None = None
    embeddings: list[list[float]] | None = None


class ContractIndexer:
    def __init__(self, embedder: DocumentEmbedder | None):
        self.embedder = embedder

    def build(self, data: bytes, filename: str) -> ContractIndex:
        passages = extract_passages(data)
        reference = " ".join(sorted(identifiers(f"{filename} {passages[0].text}")))
        if not self.embedder:
            return ContractIndex(passages, reference)
        deadline = monotonic() + INDEX_DEADLINE_SECONDS
        texts = [
            f"{passage_context(filename, reference, passage.section)}\n{passage.text}"
            for passage in passages
        ]
        vectors = []
        for start in range(0, len(texts), EMBED_BATCH):
            vectors.extend(
                self.embedder.embed(
                    texts[start : start + EMBED_BATCH], "RETRIEVAL_DOCUMENT", deadline=deadline
                )
            )
        return ContractIndex(passages, reference, self.embedder.embedding_model, vectors)


def passage_context(filename: str, reference: str, section: str | None) -> str:
    return "\n".join(filter(None, (filename, reference, section)))


def identifiers(text: str) -> set[str]:
    return {
        term
        for term in IDENTIFIER.findall(normalize_search_text(text))
        if any(character.isdigit() for character in term)
    }


def normalize_search_text(text: str) -> str:
    return normalize_name(text).translate(ARABIC_VARIANTS)


def extract_passages(data: bytes) -> list[Passage]:
    try:
        with PdfReader(BytesIO(data)) as reader:
            if reader.is_encrypted or not 1 <= len(reader.pages) <= MAX_PAGES:
                raise NoSearchableText()
            passages = []
            section = None
            for page_number, page in enumerate(reader.pages, 1):
                text = CONTROL.sub("", normalize("NFKC", page.extract_text() or ""))
                if len(text) > MAX_PAGE_TEXT:
                    raise NoSearchableText()
                blocks, section = page_passages(text, page_number, section)
                passages.extend(blocks)
                if len(passages) > MAX_PASSAGES:
                    raise NoSearchableText()
    except (PyPdfError, ValueError, RecursionError, EOFError) as exc:
        raise NoSearchableText() from exc
    if not passages:
        raise NoSearchableText()
    return passages


def page_passages(text: str, page: int, section: str | None) -> tuple[list[Passage], str | None]:
    passages = []
    paragraph: list[str] = []

    def flush() -> None:
        joined = " ".join(paragraph)
        if any(char.isalpha() for char in joined):
            passages.extend(
                Passage(page, section, part) for part in wrap(joined, width=MAX_PASSAGE_CHARS)
            )
        paragraph.clear()

    for raw in text.splitlines():
        line = " ".join(raw.split())
        if not line:
            flush()
            continue
        if match := REORDERED_HEADING.fullmatch(line):
            title, number, kind = match.groups()
            line = f"{kind} {number}: {title}"
        if len(line) <= 150 and HEADING.match(line):
            flush()
            section = line
        paragraph.append(line)
    flush()
    return passages, section
