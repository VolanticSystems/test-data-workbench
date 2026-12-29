"""Turn database names into safe file, module and class names.

Database names can contain anything: spaces, quotes, path separators, line
breaks. Nothing from a name may reach generated code or a path without passing
through this module or ``repr()``.
"""

import keyword
import re
import sys
import unicodedata
from typing import Dict, Iterable

# Windows reserves these names for devices, with or without an extension.
_RESERVED = {"con", "prn", "aux", "nul"} | {f"{p}{i}" for p in ("com", "lpt") for i in range(1, 10)}
# A generator with the name of one of these would be imported in its place when
# a script next to it runs.
_IMPORTED = set(sys.stdlib_module_names) | {"faker", "yaml", "templates"}
_MAX_LENGTH = 80


def module_name(name: str) -> str:
    """A lower-case Python module name made only of ASCII letters, digits and underscores."""
    text = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii")
    text = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", text)
    text = re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")[:_MAX_LENGTH].strip("_")
    if not text:
        return "table"
    if text[0].isdigit():
        text = f"t_{text}"
    if keyword.iskeyword(text) or text in _RESERVED or text in _IMPORTED:
        text = f"{text}_"
    return text


def class_name(module: str) -> str:
    """PascalCase form of a module name: ``order_items`` becomes ``OrderItems``."""
    return "".join(word.capitalize() for word in module.split("_"))


def module_names(names: Iterable[str]) -> Dict[str, str]:
    """A distinct module name for each database name.

    Two names can reduce to the same module name; later ones get a number.
    """
    result: Dict[str, str] = {}
    taken = set()
    for name in names:
        base = candidate = module_name(name)
        number = 2
        while class_name(candidate) in taken:
            candidate = f"{base.rstrip('_')}_{number}"
            number += 1
        taken.add(class_name(candidate))
        result[name] = candidate
    return result


def printable(name: str) -> str:
    """A name for one line of terminal or Markdown text, without control characters."""
    return "".join(ch if ch.isprintable() else "\N{REPLACEMENT CHARACTER}" for ch in name)


def markdown_code(name: str) -> str:
    """A name as Markdown inline code, whatever characters it contains."""
    text = printable(name)
    longest = max((len(run) for run in re.findall(r"`+", text)), default=0)
    fence = "`" * (longest + 1)
    pad = " " if longest else ""
    return f"{fence}{pad}{text}{pad}{fence}"
