'''
Loads the "Deep Learning with Python" PDF and turns it into an in-memory,
searchable index of book sections, built from the PDF's own bookmark outline.

Nothing extracted here is ever written to disk: the book stays local to
input/ (gitignored) and is re-parsed into memory each time the server starts.
'''
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from pypdf import PdfReader

PDF_PATH = Path(__file__).parent / "input" / "Deep_Learning_with_Python_Chollet.pdf"

# Only these top-level outline entries hold actual book content (chapters +
# appendices). Front matter (preface, contents, forum, ...) and the back-of-
# book index are skipped since they aren't useful as "expert knowledge".
INCLUDED_TOP_LEVEL_PREFIXES = ("Part ", "Appendix")

SECTION_ID_RE = re.compile(r"^([A-Z]?\d+(?:\.\d+)*)\s+(.*)$")

MAX_SECTION_CHARS = 10_000


@dataclass
class Section:
    id: str
    title: str
    breadcrumb: str
    page: int  # 1-based, human-readable page number
    start_page: int  # 0-based pypdf page index, inclusive
    end_page: int  # 0-based pypdf page index, inclusive
    chapter: str  # top-level breadcrumb entry, e.g. "1 What is deep learning?"
    text: str = field(default="", repr=False)


class KnowledgeBase:
    def __init__(self, sections: list[Section]):
        self.sections = sections
        self.by_id = {s.id: s for s in sections}

    def chapters(self) -> list[str]:
        seen = []
        for s in self.sections:
            if s.chapter not in seen:
                seen.append(s.chapter)
        return seen

    def sections_in_chapter(self, chapter: str) -> list[Section]:
        return [s for s in self.sections if s.chapter == chapter]

    def search(self, query: str, top_k: int = 5) -> list[tuple[Section, str]]:
        terms = _tokenize(query)
        if not terms:
            return []
        scored = []
        for s in self.sections:
            title_tokens = _tokenize(s.title)
            text_tokens = _tokenize(s.text)
            score = 0
            for term in terms:
                score += 5 * title_tokens.count(term)
                score += text_tokens.count(term)
            if score > 0:
                scored.append((score, s))
        scored.sort(key=lambda pair: pair[0], reverse=True)
        return [(s, _snippet(s.text, terms)) for _, s in scored[:top_k]]


def _tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def _snippet(text: str, terms: list[str], radius: int = 200) -> str:
    lower = text.lower()
    idx = -1
    for term in terms:
        idx = lower.find(term)
        if idx != -1:
            break
    if idx == -1:
        return text[: radius * 2].strip()
    start = max(0, idx - radius)
    end = min(len(text), idx + radius)
    prefix = "..." if start > 0 else ""
    suffix = "..." if end < len(text) else ""
    return prefix + text[start:end].strip() + suffix


def _flatten_outline(reader: PdfReader) -> list[dict]:
    '''Walks the PDF outline tree into a flat, document-ordered list of
    {title, page, depth, is_leaf, path} dicts, restricted to the chapter and
    appendix subtrees.'''
    flat: list[dict] = []

    def walk(items, path: list[str], depth: int):
        i = 0
        while i < len(items):
            item = items[i]
            children = items[i + 1] if i + 1 < len(items) and isinstance(items[i + 1], list) else None
            page = reader.get_destination_page_number(item)
            flat.append({
                "title": item.title,
                "page": page,
                "depth": depth,
                "is_leaf": children is None,
                "path": path + [item.title],
            })
            if children is not None:
                walk(children, path + [item.title], depth + 1)
                i += 2
            else:
                i += 1

    top_level = reader.outline
    i = 0
    while i < len(top_level):
        item = top_level[i]
        children = top_level[i + 1] if i + 1 < len(top_level) and isinstance(top_level[i + 1], list) else None
        if item.title.startswith(INCLUDED_TOP_LEVEL_PREFIXES):
            page = reader.get_destination_page_number(item)
            flat.append({
                "title": item.title,
                "page": page,
                "depth": 0,
                "is_leaf": children is None,
                "path": [item.title],
            })
            if children is not None:
                walk(children, [item.title], 1)
        if children is not None:
            i += 2
        else:
            i += 1

    return flat


def _section_id(title: str, path: list[str], used_ids: set[str]) -> str:
    match = SECTION_ID_RE.match(title)
    if match:
        candidate = match.group(1)
    else:
        # Unnumbered leaf (e.g. "Chapter summary"): qualify with the nearest
        # ancestor's number so ids stay unique and traceable to a chapter.
        ancestor_number = ""
        for ancestor in reversed(path[:-1]):
            m = SECTION_ID_RE.match(ancestor)
            if m:
                ancestor_number = m.group(1)
                break
        slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
        candidate = f"{ancestor_number}.{slug}" if ancestor_number else slug

    if candidate not in used_ids:
        return candidate
    n = 2
    while f"{candidate}-{n}" in used_ids:
        n += 1
    return f"{candidate}-{n}"


def load_knowledge_base() -> KnowledgeBase:
    reader = PdfReader(PDF_PATH)
    flat = _flatten_outline(reader)
    flat.sort(key=lambda n: n["page"])

    page_texts = [page.extract_text() or "" for page in reader.pages]
    last_page_index = len(reader.pages) - 1

    used_ids: set[str] = set()
    sections: list[Section] = []
    for i, node in enumerate(flat):
        if not node["is_leaf"]:
            continue
        start_page = node["page"]
        end_page = last_page_index
        for later in flat[i + 1:]:
            if later["page"] > start_page:
                end_page = later["page"] - 1
                break
        end_page = max(start_page, end_page)

        section_id = _section_id(node["title"], node["path"], used_ids)
        used_ids.add(section_id)

        sections.append(Section(
            id=section_id,
            title=node["title"],
            breadcrumb=" > ".join(node["path"]),
            page=start_page + 1,
            start_page=start_page,
            end_page=end_page,
            chapter=node["path"][1] if len(node["path"]) > 1 else node["path"][0],
            text="\n".join(page_texts[start_page:end_page + 1]).strip(),
        ))

    return KnowledgeBase(sections)


_kb: KnowledgeBase | None = None


def get_knowledge_base() -> KnowledgeBase:
    global _kb
    if _kb is None:
        _kb = load_knowledge_base()
    return _kb
