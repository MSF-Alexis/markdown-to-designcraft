from ..errors import require
from ..markdown.inline import OBJECT_MARK
from ..mcp import command, select


class TableService:
    def __init__(self, client, config, state):
        self.client, self.config, self.state = client, config, state

    def row(self, table, number, section="body"):
        return self.client.execute("table.goToRow", {
            "story": table["story"], "table": table["table"], "row": number, "section": section})

    def check_one(self, table):
        require(self.client.call("get_story", {"story": table["story"]})["overset"] is None,
                "Débordement du tableau après redimensionnement")

    def fit_frame(self, table):
        first = self.row(table, 1, "header")
        last = self.row(table, len(table["block"]["rows"]) - 1)
        require(first["rowBounds"] and last["rowBounds"],
                "Tableau trop grand pour le cadre; scission multipage non implémentée")
        height = last["rowBounds"][3] - first["rowBounds"][1] + 24
        require(0 < height <= self.config["table_max_height"] + .1, "Hauteur de tableau hors zone sûre")
        self.client.execute("transform.set", {"ids": [table["frame"]], "height": height, "ref": 0})
        self.check_one(table)

    def insert(self, block):
        c, s = self.client, self.state
        host = s.frames[0]
        x, y, right, _ = host["rect"]
        rectangle = [x, y, right, y + self.config["table_max_height"]]
        frame = c.execute("frame.create", {"spread": host["spread"], "rect": rectangle,
                                           "content": "text", "text": "", "caret": False})
        sid, fid = frame["story"], frame["id"]
        c.batch([select(sid, 0), command("table.insert", rows=len(block["rows"]) - 1,
                                         cols=len(block["rows"][0]), headerRows=1,
                                         width=self.config["geometry"]["width"])])
        tid = c.execute("table.get")["table"]
        c.batch([command("table.setCell", story=sid, table=tid, row=r, col=k, text=text)
                 for r, row in enumerate(block["rows"]) for k, text in enumerate(row)])
        table = {"story": sid, "frame": fid, "table": tid, "block": block}
        c.batch([command("table.select", story=sid, table=tid, what="table"),
                 command("style.paragraph.apply", name=self.config["body_style"], clearOverrides=True),
                 command("style.character.apply", name="[None]")])
        self.fit_frame(table)
        s.tables.append(table)
        c.execute("story.replaceRange", {"story": s.main_story, "start": block["start"],
                                         "end": block["end"], "text": ""})
        options = self.config.get("table_anchor", {})
        anchor = c.execute("anchored.insert", {
            "ids": [fid], "story": s.main_story, "pos": block["start"],
            "position": options.get("position", "aboveLine"),
            "align": options.get("align", "left"),
            "spaceBefore": options.get("space_before", 6),
            "spaceAfter": options.get("space_after", 12),
        })
        require(anchor["pos"] == block["start"] + 3, "Marqueur d'objet de longueur inattendue")
        data = s.expected_text.encode("utf-8")
        s.expected_text = (data[:block["start"]] + OBJECT_MARK.encode() + data[block["end"]:]).decode()

    def check_fit(self):
        for table in self.state.tables:
            story = self.client.call("get_story", {"story": table["story"]})
            require(story["overset"] is None, "Tableau trop grand pour un cadre ancré; scission multipage non implémentée")