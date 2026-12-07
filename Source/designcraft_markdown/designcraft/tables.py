from ..errors import require
from ..markdown.inline import OBJECT_MARK
from ..mcp import command, select


class TableService:
    def __init__(self, client, config, state):
        self.client, self.config, self.state = client, config, state

    def insert(self, block):
        c, s = self.client, self.state
        host = s.frames[0]; x, y, right, _ = host["rect"]
        rectangle = [x, y, right, y+self.config["table_max_height"]]
        frame = c.execute("frame.create", {"spread": host["spread"], "rect": rectangle, "content": "text", "text": "", "caret": False})
        sid, fid = frame["story"], frame["id"]
        c.batch([select(sid, 0), command("table.insert", rows=len(block["rows"])-1, cols=len(block["rows"][0]), headerRows=1, width=self.config["geometry"]["width"])])
        tid = c.execute("table.get")["table"]
        c.batch([command("table.setCell", story=sid, table=tid, row=r, col=k, text=text)
                 for r, row in enumerate(block["rows"]) for k, text in enumerate(row)])
        s.tables.append({"story": sid, "frame": fid, "table": tid, "block": block})
        c.execute("story.replaceRange", {"story": s.main_story, "start": block["start"], "end": block["end"], "text": ""})
        anchor = c.execute("anchored.insert", {"ids": [fid], "story": s.main_story, "pos": block["start"], "position": "aboveLine", "align": "left"})
        require(anchor["pos"] == block["start"]+3, "Marqueur d'objet de longueur inattendue")
        data = s.expected_text.encode("utf-8")
        s.expected_text = (data[:block["start"]]+OBJECT_MARK.encode()+data[block["end"]:]).decode()

    def check_fit(self):
        for table in self.state.tables:
            story = self.client.call("get_story", {"story": table["story"]})
            require(story["overset"] is None, "Tableau trop grand pour un cadre ancré; scission multipage non implémentée")

    def row(self, table, number, section="body"):
        return self.client.execute("table.goToRow", {"story": table["story"], "table": table["table"], "row": number, "section": section})

    def shrink_frames(self):
        if not self.state.tables: return
        anchors = self.client.execute("anchored.list", {"story": self.state.main_story})
        for table in self.state.tables:
            first = self.row(table, 1, "header")
            last = self.row(table, len(table["block"]["rows"])-1)
            require(first["rowBounds"] and last["rowBounds"], "Impossible de mesurer le tableau composé")
            height = last["rowBounds"][3]-first["rowBounds"][1]+24
            require(0 < height <= self.config["table_max_height"]+.1, "Hauteur de tableau hors zone sûre")
            anchor = next((v for v in anchors if v["pos"] == table["block"]["start"]), None)
            require(anchor is not None, "Ancre du tableau introuvable")
            width, old_height = anchor["size"]
            self.client.execute("anchored.resize", {"story": self.state.main_story, "index": anchor["index"], "from": [0, 0, width, old_height], "to": [0, 0, width, height], "content": False})
            self.check_one(table)

    def check_one(self, table):
        require(self.client.call("get_story", {"story": table["story"]})["overset"] is None,
                "Débordement du tableau après redimensionnement")
