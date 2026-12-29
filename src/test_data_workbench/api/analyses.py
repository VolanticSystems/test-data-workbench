"""Schema analyses kept in memory, so that later requests can build on them.

The store belongs to one server process and is empty after a restart.
"""

from collections import OrderedDict
from dataclasses import dataclass
from threading import Lock
from typing import List, Optional

from test_data_workbench.api.models import SchemaAnalysisResponse
from test_data_workbench.core.models import SchemaInfo

MAX_ANALYSES = 50


@dataclass
class StoredAnalysis:
    """An analyzed schema and the response that described it."""
    schema: SchemaInfo
    response: SchemaAnalysisResponse


class AnalysisStore:
    """The most recently used analyses, keyed by connection string."""

    def __init__(self, limit: int = MAX_ANALYSES):
        self._items: "OrderedDict[str, StoredAnalysis]" = OrderedDict()
        self._limit = limit
        self._lock = Lock()

    def __len__(self) -> int:
        return len(self._items)

    def add(self, connection_string: str, analysis: StoredAnalysis) -> None:
        with self._lock:
            self._items[connection_string] = analysis
            self._items.move_to_end(connection_string)
            while len(self._items) > self._limit:
                self._items.popitem(last=False)

    def get(self, connection_string: str) -> Optional[StoredAnalysis]:
        with self._lock:
            analysis = self._items.get(connection_string)
            if analysis:
                self._items.move_to_end(connection_string)
            return analysis

    def find(self, database_name: Optional[str] = None) -> Optional[StoredAnalysis]:
        """The latest analysis, or the latest one for the named database."""
        with self._lock:
            for analysis in reversed(self._items.values()):
                if database_name is None or analysis.schema.database_name == database_name:
                    return analysis
        return None

    def names(self) -> List[str]:
        with self._lock:
            return sorted({item.schema.database_name for item in self._items.values()})

    def clear(self) -> int:
        with self._lock:
            count = len(self._items)
            self._items.clear()
            return count


analyses = AnalysisStore()
