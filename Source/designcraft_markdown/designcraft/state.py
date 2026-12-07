from dataclasses import dataclass, field


@dataclass
class ImportState:
    main_story: int | None = None
    expected_text: str = ""
    frames: list = field(default_factory=list)
    tables: list = field(default_factory=list)
    initial: dict = field(default_factory=dict)
    cover_spread: dict = field(default_factory=dict)
    cover_stories: dict = field(default_factory=dict)


def pages(document):
    return [(spread["index"], page) for spread in document["spreads"] for page in spread["pages"]]


def stable_story(story):
    return {k: v for k, v in story.items() if k not in ("overset", "oversetChars", "lines")}
