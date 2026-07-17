"""Shared helper for deterministic, reproducible generation.

Both ``tdw deploy`` and ``tdw demo`` accept an optional ``--seed`` flag.
When given, this is called once at CLI entry - before any schema
analysis, database population, or code generation happens - so every
downstream call into Python's ``random`` module or Faker draws from the
same deterministic state.
"""

from __future__ import annotations

import random
from typing import Optional

from faker import Faker


def seed_generation(seed: Optional[int]) -> None:
    """Seed Python's random module and Faker for reproducible output.

    A no-op when ``seed`` is ``None`` (the default, unseeded behavior).
    """
    if seed is None:
        return
    random.seed(seed)
    Faker.seed(seed)
