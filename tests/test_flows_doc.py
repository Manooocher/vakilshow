"""docs/ux/flows.md quotes the exact Persian texts; they must stay identical to app/texts/fa.py.

The owner may comment on either file. This test makes a change in one fail until the other
matches, so the documented conversation is always the one the bot sends.
"""

import re
from pathlib import Path

from app.texts import fa

FLOWS = Path(__file__).resolve().parents[1] / "docs" / "ux" / "flows.md"
BLOCK = re.compile(r"```fa:(\w+)\n(.*?)\n```", re.S)


def quoted_texts() -> list[tuple[str, str]]:
    return BLOCK.findall(FLOWS.read_text(encoding="utf-8"))


def test_flows_quotes_texts_exactly() -> None:
    blocks = quoted_texts()
    assert blocks, "flows.md has no quoted texts"
    for name, text in blocks:
        assert hasattr(fa, name), f"flows.md quotes {name}, which fa.py does not define"
        assert getattr(fa, name) == text, f"{name} differs between flows.md and fa.py"


def test_each_text_is_quoted_once() -> None:
    names = [name for name, _ in quoted_texts()]
    assert len(names) == len(set(names))
