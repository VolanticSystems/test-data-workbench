"""Schema analyses kept in memory, so that later requests can build on them.

The store belongs to one server process and is empty after a restart.
"""

import uuid
from collections import OrderedDict
from dataclasses import dataclass
from threading import Lock
from typing import Hashable, List, Optional

from test_data_workbench.api.models import SchemaAnalysisResponse
from test_data_workbench.core.models import SchemaInfo

MAX_ANALYSES = 50


class AmbiguousName(LookupError):
    """Several analyzed databases share the requested name."""


@dataclass
class StoredAnalysis:
    """An analyzed schema and the response that described it."""
    schema: SchemaInfo
    response: SchemaAnalysisResponse


class AnalysisStore:
    """The most recent analysis of each database, up to a limit."""

    def __init__(self, limit: int = MAX_ANALYSES):
        self._items: "OrderedDict[Hashable, StoredAnalysis]" = OrderedDict()
        self._limit = limit
        self._lock = Lock()

    @staticmethod
    def new_id() -> str:
        return uuid.uuid4().hex

    def __len__(self) -> int:
        return len(self._items)

    def add(self, key: Hashable, analysis: StoredAnalysis) -> None:
        with self._lock:
            self._items[key] = analysis
            self._items.move_to_end(key)
            while len(self._items) > self._limit:
                self._items.popitem(last=False)

    def find(self, name_or_id: Optional[str] = None) -> Optional[StoredAnalysis]:
        """An analysis by id or database name, or the latest one if neither is given."""
        with self._lock:
            items = list(self._items.values())
        if name_or_id is None:
            return items[-1] if items else None
        for item in items:
            if item.response.analysis_id == name_or_id:
                return item
        named = [item for item in items if item.schema.database_name == name_or_id]
        if len(named) > 1:
            raise AmbiguousName(
                f"{len(named)} analyzed databases are named '{name_or_id}'. Use analysis_id instead.")
        return named[0] if named else None

    def names(self) -> List[str]:
        with self._lock:
            return sorted({item.schema.database_name for item in self._items.values()})

    def clear(self) -> int:
        with self._lock:
            count = len(self._items)
            self._items.clear()
            return count


analyses = AnalysisStore()
