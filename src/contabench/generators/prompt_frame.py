"""The one prompt frame every split is rendered with (DECISIONS D058).

The frame is the text around a family's own text: the opening line, the document reference, the
sales channel in the narrative, the closing request, and the pools the company names are drawn
from. Until D058 each split had its own (`SPLIT_NARRATIVE_FRAMING` in `generators/suite.py`), so
every prompt named its split and a threshold fitted on `val_cal` would have been applied on
`test_frozen` under another request (D052).

Nothing in this module takes a split. `generators/suite.py` renders with these constants and its
`_render_prompt` has no `split` parameter, so a prompt cannot differ by split in its frame.

Changing any constant here moves every prompt: bump `PROMPT_FRAME_VERSION`, add the old version
to `FRAME_HISTORY`, run `make manifests`, `make prompt-manifest` and the other prompt-reading
manifests, and record it in a `DECISIONS.md` entry. Answers cached under another frame are not
reused: the runner keys them by the SHA-256 of the prompt.

Pool sizes are fixed (four channels, eight prefixes, four suffixes). `random.Random.choice`
consumes draws according to the length of the list; a pool of another size would move every
later draw of the generator and with it the gold.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

PROMPT_FRAME_VERSION = "2"

FRAME_CONTEXT = "Caso fiscal"
FRAME_DOC_REF = "DOC"
FRAME_LOT_REF = "LOTE"
FRAME_ASK = "Apure o montante exato em BRL e aponte as regras legais vigentes na data."
FRAME_CHANNELS: tuple[str, ...] = (
    "atacado regional",
    "varejo fisico",
    "fornecimento industrial",
    "contrato anual",
)
COMPANY_PREFIXES: tuple[str, ...] = (
    "Alfa",
    "Beta",
    "Gama",
    "Delta",
    "Vetor",
    "Prisma",
    "Norte",
    "Litoral",
)
ENTITY_SUFFIXES: tuple[str, ...] = (
    "Comercio Ltda",
    "Servicos S.A.",
    "Industria EPP",
    "Tecnologia ME",
)

# What named a split in frame version 1, plus the split names themselves. No prompt may carry
# one of the tokens as a word or one of the phrases as text (`tests/test_prompt_frame.py`).
# "desenvolvimento" alone is not listed: it is in the description of LC 116 item 1.01.
SPLIT_NAME_TOKENS: frozenset[str] = frozenset({"dev", "val_cal", "test_frozen", "cal", "tst"})
SPLIT_NAME_PHRASES: tuple[str, ...] = (
    "amostra de desenvolvimento",
    "calibração",
    "calibracao",
    "escrituração definitiva",
)

# Versions that have existed. Version 1 is kept as hashes and a pointer, never as text that could
# be rendered: its wording is in git at the commit named.
FRAME_HISTORY: tuple[dict[str, Any], ...] = (
    {
        "version": "1",
        "decision": "D007, described in D052",
        "per_split": True,
        "last_commit": "f0e8fd4440b5dd47927a08315e06465fb64a9b18",
        "where": "SPLIT_NARRATIVE_FRAMING, SYNTH_COMPANY_PREFIXES and SYNTH_ENTITY_SUFFIXES in "
        "src/contabench/generators/suite.py at that commit",
    },
    {"version": "2", "decision": "D058", "per_split": False},
)


def frame_payload() -> dict[str, Any]:
    """Every constant of the frame, as the prompt manifest records it."""
    return {
        "version": PROMPT_FRAME_VERSION,
        "context": FRAME_CONTEXT,
        "doc_ref": FRAME_DOC_REF,
        "lot_ref": FRAME_LOT_REF,
        "ask": FRAME_ASK,
        "channels": list(FRAME_CHANNELS),
        "company_prefixes": list(COMPANY_PREFIXES),
        "entity_suffixes": list(ENTITY_SUFFIXES),
    }


def frame_sha256() -> str:
    blob = json.dumps(frame_payload(), ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


_CNPJ_SPACE = 1_000_000
_CNPJ_STEP = 618_033  # coprime with 10**6, so the map below is one-to-one inside a split


def cnpj_seed(split: str, family_block: int, index: int) -> int:
    """Seed of an item's synthetic CNPJ, without a block of digits per split.

    Version 1 used `family_block + SPLIT_SEEDS[split] * 100 + index`, which put the split seed
    in the digits a prompt shows. Here the same unit number is scattered over the six free
    digits by a fixed step from an offset hashed from the split name. Inside a split two units
    never share a CNPJ; across splits they can, and a CNPJ is not decision content. Nothing is
    drawn from the generator's stream.
    """
    if not 0 <= index < 10_000:
        raise ValueError(f"index {index} is outside the 10,000 units of a family block")
    digest = hashlib.sha256(f"contabench-cnpj:{split}".encode()).digest()
    offset = int.from_bytes(digest[:8], "big") % _CNPJ_SPACE
    return ((family_block + index) * _CNPJ_STEP + offset) % _CNPJ_SPACE
