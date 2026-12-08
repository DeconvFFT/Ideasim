"""Dependency licence policy: no AGPL or GPL (LGPL is allowed). MiroFish is AGPL; this is a clean-room build."""
import re

_LGPL = re.compile(r"\bLGPL|Lesser General Public", re.I)
_GPL = re.compile(r"\bA?GPL|Affero|General Public License", re.I)


def forbidden(licence: str) -> bool:
    for part in re.split(r";|\bOR\b|\bAND\b|,", licence or ""):
        if _LGPL.search(part):
            continue
        if _GPL.search(part):
            return True
    return False
