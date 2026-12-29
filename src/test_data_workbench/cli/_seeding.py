"""Seed the demo database, so that ``tdw demo --seed`` builds the same one every time."""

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
