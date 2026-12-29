from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Optional

from app.models import Scheme

DEFAULT_KB_PATH = Path(__file__).resolve().parent.parent / "data" / "schemes.json"


class KnowledgeBase:
    """Loads and indexes verified government scheme records from JSON."""

    def __init__(self, path: Optional[Path] = None) -> None:
        self.path = path or DEFAULT_KB_PATH
        self._schemes: List[Scheme] = []
        self._by_id: Dict[str, Scheme] = {}
        self.reload()

    def reload(self) -> None:
        raw = json.loads(self.path.read_text(encoding="utf-8"))
        schemes = [Scheme.model_validate(item) for item in raw]
        self._schemes = schemes
        self._by_id = {s.id: s for s in schemes}

    def all(self, category: Optional[str] = None, state: Optional[str] = None) -> List[Scheme]:
        items = self._schemes
        if category:
            cat_lower = category.strip().lower()
            items = [s for s in items if s.category.lower() == cat_lower]
        if state:
            st_lower = state.strip().lower()
            items = [
                s for s in items
                if not s.states or any(st.lower() == st_lower for st in s.states)
            ]
        return items

    def get(self, scheme_id: str) -> Optional[Scheme]:
        return self._by_id.get(scheme_id)

    def categories(self) -> List[str]:
        return sorted({s.category for s in self._schemes})

    def count(self) -> int:
        return len(self._schemes)


_kb_instance: Optional[KnowledgeBase] = None


def get_knowledge_base() -> KnowledgeBase:
    global _kb_instance
    if _kb_instance is None:
        _kb_instance = KnowledgeBase()
    return _kb_instance
