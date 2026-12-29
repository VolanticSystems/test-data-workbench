"""Choose a Faker expression for a column whose name contains "name"."""

import re

_THINGS = {"product", "item", "category", "project", "department", "event", "plan", "tag", "role", "team"}
_PEOPLE = {
    "user", "customer", "client", "person", "people", "employee", "contact", "author", "staff",
    "member", "student", "teacher", "patient", "doctor", "guest", "passenger", "driver", "player",
}


def _words(name: str) -> set:
    """Split snake_case and camelCase into lower-case words, each also without a plural s."""
    words = re.findall(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])|\d+", name)
    lowered = {word.lower() for word in words}
    return lowered | {word[:-1] for word in lowered if word.endswith("s")}


def name_expression(column_name: str, table_name: str = "") -> str:
    """Return source code that produces a value for a name column.

    A bare ``name`` is a person only in a table about people; elsewhere it is
    the title of a thing, such as a category.
    """
    column = _words(column_name)
    joined = re.sub(r"[^a-z0-9]", "", column_name.lower())

    if column & {"first", "given", "middle", "firstname", "forename", "fname"}:
        return "self.fake.first_name()"
    if column & {"last", "family", "lastname", "surname", "lname"}:
        return "self.fake.last_name()"
    if joined.endswith(("username", "loginname", "screenname", "nickname")):
        return "self.fake.unique.user_name()"
    if column & {"company", "organization", "organisation", "employer", "vendor", "supplier"}:
        return "self.fake.company()"
    if column & {"file", "filename"}:
        return "self.fake.file_name()"
    if column & {"domain", "host", "hostname"}:
        return "self.fake.domain_name()"

    is_bare = joined == "name" and not _words(table_name) & _PEOPLE
    if column & _THINGS or is_bare:
        return "' '.join(self.fake.words(2)).title()"
    return "self.fake.name()"
