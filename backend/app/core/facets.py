"""Counts for the filters of a management list.

A query groups the searched records by every filterable value once; this works out how many
match the chosen filters, and how many each choice of each filter would show.
"""

from collections.abc import Mapping, Sequence

from app.core.schemas import Choice


def tally(
    groups: Sequence[Sequence],
    chosen: Mapping[str, str | None],
    values: Mapping[str, Sequence[str]],
) -> tuple[int, dict[str, list[Choice]]]:
    """`groups` rows hold one value per filter, in the order of `chosen`, then a count.

    `chosen` maps each filter to the value asked for, or None. `values` lists its choices.
    A choice is counted under all the *other* filters, never under its own.
    """
    names = list(chosen)

    def matching(wanted: Mapping[str, str | None]) -> int:
        return sum(
            row[-1]
            for row in groups
            if all(wanted[n] is None or row[i] == wanted[n] for i, n in enumerate(names))
        )

    options = {
        name: [
            Choice(value=value, count=matching({**chosen, name: value}))
            for value in values[name]
        ]
        for name in names
    }
    return matching(chosen), options
