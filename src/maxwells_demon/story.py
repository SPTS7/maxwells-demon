"""`papers/<slug>/story.md`: the paper on one page, agreed before the draft is written."""
import re

HEADINGS = ("Question", "Answer in one sentence", "The figure that shows it",
            "Why it matters", "Limits", "Main article", "Supplement", "Left out")
PLACES = HEADINGS[-3:]
_HINTS = {
    "Question": "One question a physicist outside this problem would understand.",
    "Answer in one sentence": "With its number, if it has one.",
    "The figure that shows it": "What is on the axes and what the reader sees.",
    "Why it matters": "What changes for someone who does not use this system or method.",
    "Limits": "What was not tested, and the choices the answer may depend on.",
    "Main article": "Claims the answer cannot do without: C-nnnn, and why.",
    "Supplement": "Claims a careful reader will look for: C-nnnn.",
    "Left out": "Claims this paper does not need: C-nnnn.",
}


def template(title: str) -> str:
    return f"# {title}: the story\n\n" + "\n".join(
        f"## {h}\n\n<!-- {_HINTS[h]} -->\n" for h in HEADINGS)


def sections(text: str) -> dict[str, str]:
    """{heading: its text without comments}."""
    parts = re.split(r"^## +(.+?) *$", re.sub(r"<!--.*?-->", "", text, flags=re.S), flags=re.M)
    return {h: body.strip() for h, body in zip(parts[1::2], parts[2::2])}


def gaps(text: str, claims: list[str]) -> list[str]:
    """What the page still lacks: empty parts, and listed claims with no place or two."""
    s = sections(text)
    out = [f"'{h}' is empty" for h in HEADINGS[:-2] if not s.get(h)]
    for cid in claims:
        n = sum(re.search(rf"\b{cid}\b", s.get(p, "")) is not None for p in PLACES)
        if n != 1:
            out.append(f"{cid} is in {'none' if n == 0 else 'more than one'} of "
                       + ", ".join(PLACES))
    return out
