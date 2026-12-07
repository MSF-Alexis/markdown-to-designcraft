from ..errors import require
from .state import pages


def frame_rectangle(page, config, first=False):
    g = config["geometry"]; x0, y0, x1, y1 = page["bounds"]
    require(abs(x1-x0-g["page_width"]) < 1 and abs(y1-y0-g["page_height"]) < 1,
            "Format différent du modèle configuré; adapter geometry")
    rectangle = [x0+g["left"], y0+g["top"], x0+g["left"]+g["width"], y0+g["first_bottom" if first else "bottom"]]
    require(rectangle[0] >= x0 and rectangle[2] <= x1+.1 and rectangle[1] >= y0 and rectangle[3] <= y1,
            "Cadre hors de la page")
    margins = page.get("margins", {})
    require(rectangle[1] >= y0+margins.get("top", 0)-.1 and rectangle[3] <= y1-margins.get("bottom", 0)+.1,
            "Zone sûre incompatible avec les marges verticales")
    require(page.get("columns") == 1, "Modèle à plusieurs colonnes non pris en charge")
    if page.get("columnRects"):
        column = page["columnRects"][0]
        require(rectangle[0] >= column[0]-.1 and rectangle[2] <= column[2]+.1,
                "Zone sûre incompatible avec les marges horizontales")
    return rectangle


class LayoutService:
    def __init__(self, client, config, state):
        self.client, self.config, self.state = client, config, state

    def add_page(self, first=False):
        c, s = self.client, self.state
        c.execute("layout.pages.insert", {"count": 1, "parent": self.config["parent"]})
        document = c.call("inspect_document")
        spread, page = pages(document)[-1]
        require(page["parent"] == self.config["parent"], "Parent non appliqué")
        rectangle = frame_rectangle(page, self.config, first)
        if first:
            result = c.execute("frame.create", {"spread": spread, "rect": rectangle, "content": "text", "text": "", "caret": False})
            s.main_story = result["story"]; identifier = result["id"]
        else:
            result = c.execute("text.thread", {"from": s.frames[-1]["id"], "rect": rectangle, "spread": spread, "autoflow": False})
            require(result["story"] == s.main_story, "L'histoire principale a changé")
            identifier = result["to"]
        s.frames.append({"id": identifier, "page": page["index"], "rect": rectangle, "spread": spread})

    def paginate(self):
        previous, stagnant = None, 0
        while True:
            story = self.client.call("get_story", {"story": self.state.main_story})
            require(story["text"] == self.state.expected_text, "Texte altéré pendant la pagination")
            if story["overset"] is None: return
            position = story["overset"]
            stagnant = stagnant+1 if position == previous else 0; previous = position
            require(stagnant < 3, "Débordement sans progression: objet trop haut ou contrainte de composition")
            require(len(self.state.frames) < self.config["max_pages"], "Limite de pages atteinte")
            self.add_page()

    def remove_unused_tail(self):
        c, s = self.client, self.state
        while len(s.frames) > 1:
            last, before = s.frames[-1], s.frames[-2]
            c.execute("text.unthread", {"frame": before["id"], "side": "after"})
            if c.call("get_story", {"story": s.main_story})["overset"] is not None:
                c.execute("text.thread", {"from": before["id"], "to": last["id"], "autoflow": False})
                return
            c.execute("layout.pages.delete", {"pages": [last["page"]]})
            s.frames.pop()
