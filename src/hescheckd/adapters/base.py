from __future__ import annotations
import re
from ..models import Evidence


def normalize_tag(tag: str) -> str:
    return re.sub(r"[\W_]", "", tag.lstrip("#")).lower()


def tag_in_text(tag: str, text: str) -> bool:
    """Tag-presence filter: the tag must appear as a hashtag-like token.
    Case-insensitive; the spelling variants #ABCDuluGaSih / #abcdulugasih match."""
    t = normalize_tag(tag)
    return bool(re.search(r"#?" + re.escape(t) + r"(?!\w)", text.lower().replace("_", "")))


class Adapter:
    source = "base"
    origin = "server"

    async def fetch(self, tag: str) -> Evidence:
        raise NotImplementedError

    def unavailable(self, tag: str, why: str, status: str = "unavailable") -> Evidence:
        return Evidence(tag=tag, source=self.source, status=status, notes=why, origin=self.origin)
