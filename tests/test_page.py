"""Checks on the interactive page's HTML that do not need a browser."""

from html.parser import HTMLParser
from pathlib import Path

PAGE = Path("docs/index.html")


class _Collector(HTMLParser):
    """Records the text inside elements with an id or a data-* attribute."""

    def __init__(self):
        super().__init__()
        self.open = []  # (key, text so far) for elements we are inside
        self.text = {}

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        keys = [f"#{attrs['id']}"] if "id" in attrs else []
        keys += [f"[{name}]" for name in attrs if name.startswith("data-")]
        self.open.append((tag, keys))
        for key in keys:
            self.text.setdefault(key, [])
            self.text[key].append("")

    def handle_endtag(self, tag):
        while self.open:
            open_tag, _ = self.open.pop()
            if open_tag == tag:
                break

    def handle_data(self, data):
        for _, keys in self.open:
            for key in keys:
                self.text[key][-1] += data


def _texts():
    collector = _Collector()
    collector.feed(PAGE.read_text())
    return collector.text


def test_the_page_states_its_limitations_including_the_gold_window():
    section = " ".join(_texts().get("#limitations", [""]))
    assert "gold" in section.lower()
    assert "chosen in 2026" in section
    assert "#limitations" in PAGE.read_text()  # the link goes to the README's section


def test_window_and_fee_sentences_read_without_javascript():
    texts = _texts()
    for key in ("[data-period]", "[data-fee]", "[data-train]", "[data-test]"):
        assert texts.get(key), key
        assert all(text.strip() for text in texts[key]), key
