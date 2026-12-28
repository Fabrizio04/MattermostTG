import random
import pytest

from func.markdown import escape_markdown, escape_message, unescape_markdown

def telegram_parse(text):
    """Riproduzione semplificata del parser Markdown (legacy) di Telegram.
    Restituisce il testo mostrato, oppure ValueError dove Telegram risponderebbe 400."""
    out = []
    i = 0
    while i < len(text):
        c = text[i]
        if c == "\\" and text[i + 1:i + 2] in ("_", "*", "`", "["):
            out.append(text[i + 1])
            i += 2
            continue
        if c not in "_*`[":
            out.append(c)
            i += 1
            continue

        end = "```" if text.startswith("```", i) else ("]" if c == "[" else c)
        start = i + (3 if end == "```" else 1)
        stop = text.find(end, start)
        if stop == -1:
            raise ValueError("can't parse entities")
        out.append(text[start:stop])
        i = stop + len(end)

        if c == "[" and text[i:i + 1] == "(":
            stop = text.find(")", i)
            if stop == -1:
                raise ValueError("can't parse entities")
            i = stop + 1
    return "".join(out)

def test_unescaped_text_is_rejected():
    with pytest.raises(ValueError):
        telegram_parse("@mario_rossi")

@pytest.mark.parametrize("text", [
    "@mario_rossi", "my_var e other_var", "2 * 3", "array[0", "un ` solo", "**bold**", "C:\\_dir\\", "\\*"
])
def test_text_is_shown_unchanged(text):
    assert telegram_parse(escape_markdown(text)) == text
    assert telegram_parse(escape_message(text)) == text
    assert unescape_markdown(escape_markdown(text)) == text

@pytest.mark.parametrize("text", [
    "`my_var`", "```python\nmy_var = a[0] * 2\n```", "[la_guida](https://example.com/my_page)"
])
def test_code_and_links_are_kept(text):
    assert escape_message(text) == text
    assert escape_message(f"a_b {text} c*d") == f"a\\_b {text} c\\*d"

def test_random_text_is_always_valid():
    rnd = random.Random(0)
    parts = ["_", "*", "`", "```", "[", "]", "(", ")", "\\", "a", " ", "\n", "[a](https://b.c)"]
    for _ in range(20000):
        telegram_parse(escape_message("".join(rnd.choices(parts, k=rnd.randint(1, 14)))))
