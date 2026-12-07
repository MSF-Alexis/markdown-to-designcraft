from ..errors import require
from ..files import utf8_len


def chapter_groups(blocks):
    groups, current = [], []
    for index, block in enumerate(blocks):
        if block["style"] == "Titre Chapitre" and current:
            groups.append(current); current = []
        current.append((index, block))
    if current: groups.append(current)
    return groups


def insert_text(client, plan, state, layout):
    if state.initial["pageCount"] > 1:
        client.execute("layout.pages.delete", {"pages": list(range(1, state.initial["pageCount"]))})
    layout.add_page(first=True)
    position, expected = 0, ""
    for group in chapter_groups(plan["blocks"]):
        chunk = "".join(("\n" if index else "")+block["text"] for index, block in group)
        client.execute("story.replaceRange", {"story": state.main_story, "start": position, "end": position, "text": chunk})
        expected += chunk; position += utf8_len(chunk)
        story = client.call("get_story", {"story": state.main_story})
        require(story["text"] == expected, "Texte incorrect après ajout d'un chapitre")
        require(story["frames"] == [f["id"] for f in state.frames], "Chaîne incorrecte après ajout d'un chapitre")
    state.expected_text = expected
