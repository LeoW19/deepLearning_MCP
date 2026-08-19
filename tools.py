'''
Tool, resource, and prompt registrations for the Deep Learning with Python
knowledge-base MCP server. Import register(mcp) from server.py after the
MCPServer instance is created.
'''
from __future__ import annotations

from mcp.server.mcpserver import MCPServer

from knowledge_base import MAX_SECTION_CHARS, get_knowledge_base


def register(mcp: MCPServer) -> None:

    @mcp.tool()
    def search_book(query: str, top_k: int = 5) -> list[dict]:
        '''Search "Deep Learning with Python" (Chollet) for sections relevant
        to a topic or question. Returns ranked sections with a short snippet
        of surrounding text. Use get_section with the returned id to fetch
        the full text of a promising result.'''
        kb = get_knowledge_base()
        results = kb.search(query, top_k=top_k)
        return [
            {
                "id": section.id,
                "title": section.title,
                "breadcrumb": section.breadcrumb,
                "page": section.page,
                "snippet": snippet,
            }
            for section, snippet in results
        ]

    @mcp.tool()
    def get_section(section_id: str) -> dict:
        '''Fetch the full text of one book section by its id (e.g. "3.4.3"
        or "6.2.2"), as returned by search_book or list_sections. Text is
        truncated with a note if the section is unusually long.'''
        kb = get_knowledge_base()
        section = kb.by_id.get(section_id)
        if section is None:
            return {"error": f"No section with id '{section_id}'. Use list_sections or search_book to find valid ids."}
        text = section.text
        truncated = len(text) > MAX_SECTION_CHARS
        if truncated:
            text = text[:MAX_SECTION_CHARS]
        return {
            "id": section.id,
            "title": section.title,
            "breadcrumb": section.breadcrumb,
            "page": section.page,
            "text": text,
            "truncated": truncated,
        }

    @mcp.tool()
    def list_sections(chapter: str | None = None) -> list[dict]:
        '''Browse the book's structure. With no argument, lists the top-level
        chapters/appendices (use one of these as the chapter argument). With
        a chapter given (exact string as returned here), lists that
        chapter's sections with their ids.'''
        kb = get_knowledge_base()
        if chapter is None:
            return [{"chapter": c} for c in kb.chapters()]
        return [
            {"id": s.id, "title": s.title, "page": s.page}
            for s in kb.sections_in_chapter(chapter)
        ]

    @mcp.resource("book://toc")
    def table_of_contents() -> str:
        '''Full table of contents of "Deep Learning with Python", with
        section ids and page numbers.'''
        kb = get_knowledge_base()
        lines = []
        current_chapter = None
        for section in kb.sections:
            if section.chapter != current_chapter:
                current_chapter = section.chapter
                lines.append(f"\n{current_chapter}")
            indent = "  " * (section.breadcrumb.count(">"))
            lines.append(f"{indent}[{section.id}] {section.title} (p. {section.page})")
        return "\n".join(lines).strip()

    @mcp.prompt()
    def explain_concept(topic: str) -> str:
        '''Explain a deep learning / machine learning concept as an expert
        grounded in "Deep Learning with Python" by Francois Chollet.'''
        return (
            f"You are a deep learning expert grounded in Francois Chollet's book "
            f"\"Deep Learning with Python\". Use the search_book and get_section "
            f"tools to find the material most relevant to \"{topic}\", then explain "
            f"it clearly and accurately. Cite the section id and page number for "
            f"any claim you draw from the book, and include the book's Keras code "
            f"examples where they are relevant."
        )
