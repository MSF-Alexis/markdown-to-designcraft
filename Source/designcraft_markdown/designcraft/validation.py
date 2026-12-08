import os
from ..errors import require
from ..files import fingerprint, write_json
from ..mcp import command, select
from .state import pages, stable_story
from .fonts import unresolved_fonts


def check_cover(client, document, state):
    cover = next(s for s in document["spreads"] if any(p["index"] == 0 for p in s["pages"]))
    require(cover == state.cover_spread, "Couverture modifiée dans les champs inspectables")
    for sid, before in state.cover_stories.items():
        require(stable_story(client.call("get_story", {"story": sid})) == before, "Texte de couverture modifié")
    for key in ("parents", "paragraphStyles", "characterStyles", "swatches"):
        require(document[key] == state.initial[key], f"Champ de modèle modifié: {key}")


def check_frames(document, story, state, config):
    require(story["frames"] == [f["id"] for f in state.frames], "Chaîne finale incorrecte")
    require(document["pageCount"] == len(state.frames)+1, "Pages supplémentaires inattendues")
    for frame in state.frames:
        spread, page = next((si, pg) for si, pg in pages(document) if pg["index"] == frame["page"])
        items = next(s["items"] for s in document["spreads"] if s["index"] == spread)
        matches = [it for it in items if it.get("story") == state.main_story and it["bounds"] == frame["rect"]]
        require(len(matches) == 1 and matches[0]["id"] == frame["id"], "Cadre principal absent, dupliqué ou déplacé")
        require(page["parent"] == config["parent"], "Parent final incorrect")


def check_styles(client, plan, state):
    steps = []
    for block in plan["blocks"]:
        steps += [select(state.main_story, block["start"]), command("type.selectionAttrs")]
        for run in block["runs"]:
            steps += [select(state.main_story, block["start"]+run["start"], block["start"]+run["end"]), command("type.selectionAttrs")]
    results = iter(client.batch(steps)[1::2])
    for block in plan["blocks"]:
        value = next(results)
        require(value["paragraphStyle"] == block["style"], f"Style de paragraphe incorrect ligne {block['line']}")
        item = block.get("list")
        if item:
            para = value["para"]
            require(para.get("listType") == item["kind"] and para.get("leftIndent") == 18*item["depth"] and para.get("firstLineIndent") == -18,
                    f"Structure de liste incorrecte ligne {block['line']}")
        else: require(value["paraOverrides"] == 0, f"Surcharge de paragraphe ligne {block['line']}")
        for run in block["runs"]:
            value = next(results)
            require(value["characterStyle"] == (run["style"] or "[None]") and value["charOverrides"] == 0,
                    f"Style/surcharge de caractère incorrect ligne {block['line']}")


def check_tables(client, state, config):
    for table in state.tables:
        target = {"story": table["story"], "table": table["table"]}
        content = client.execute("table.get", target)
        expected = {(r, k): text for r, row in enumerate(table["block"]["rows"]) for k, text in enumerate(row)}
        require({(c["row"], c["col"]): c["text"] for c in content["cells"]} == expected, "Texte des cellules incorrect")
        client.execute("table.select", {**target, "what": "table"})
        attributes = client.execute("type.selectionAttrs", {"mixed": True})
        require(attributes["paragraphStyle"] == config["body_style"] and not attributes.get("paraMixed"), "Styles de cellules hétérogènes")


def check_links(client, plan, state):
    all_links = client.execute("hyperlink.list")
    own = [h for h in all_links if h.get("source", {}).get("story") == state.main_story]
    expected = [(b["start"]+r["start"], b["start"]+r["end"], r["url"])
                for b in plan["blocks"] for r in b["runs"] if r["url"]]
    actual = [(h["source"]["start"], h["source"]["end"], h["dest"]["value"]) for h in own]
    require(sorted(actual) == sorted(expected), "Destinations ou plages d'hyperliens incorrectes")
    return len(expected)


def required_fonts(plan):
    paragraph = {b["style"] for b in plan["blocks"]}
    character = {r["style"] for b in plan["blocks"] for r in b["runs"] if r["style"]}
    needs = set()
    if "Sous-Titre Niv.2 Bleu Clair" in paragraph:
        needs.add(("SansSerifBldFLF", "Regular"))
    if "Titre Chapitre" in paragraph or any(s.startswith("Mot en gras") for s in character):
        needs.add(("Arial", "Medium"))
    return needs

def report_fonts(client, plan, state, folder):
    seen = {}
    for block in plan["blocks"]:
        if block["kind"] == "table":
            continue
        seen.setdefault(block["style"], {"line": block["line"], "start": block["start"], "end": block["start"]})
        for run in block["runs"]:
            if run["style"]:
                seen.setdefault("char:" + run["style"], {
                    "line": block["line"],
                    "start": block["start"] + run["start"], "end": block["start"] + run["end"]})
    steps = []
    for item in seen.values():
        steps += [select(state.main_story, item["start"], item["end"]), command("type.selectionAttrs")]
    values = client.batch(steps)[1::2]
    write_json(folder / "fonts-usage.json",
               {key: {"line": item["line"], "attrs": attrs} for (key, item), attrs in zip(seen.items(), values)})

def verify(client, settings, plan, state, folder):
    document = client.call("inspect_document")
    require(os.path.normcase(os.path.abspath(document.get("path") or "")) == os.path.normcase(str(settings.target)), "Le document actif a changé pendant l'import")
    story = client.call("get_story", {"story": state.main_story})
    require(story["text"] == state.expected_text, "Comparaison du texte final échouée")
    require(story["overset"] is None, "Histoire principale en débordement")
    check_cover(client, document, state)
    check_frames(document, story, state, settings.styles)
    check_styles(client, plan, state)
    check_tables(client, state, settings.styles)
    links = check_links(client, plan, state)
    fonts = client.execute("font.list")
    write_json(folder/"fonts-after.json", fonts)
    require(not unresolved_fonts(fonts), "Police utilisée non résolue; voir fonts-after.json")
    report_fonts(client, plan, state, folder)
    preflight = client.execute("preflight.run"); write_json(folder/"preflight.json", preflight)
    require(isinstance(preflight, dict) and isinstance(preflight.get("issues"), list), "Format de précontrôle inconnu")
    blocking = [i for i in preflight["issues"] if str(i.get("severity", "")).lower() != "warning"]
    require(not blocking, f"Précontrôle à résoudre: {blocking}")
    write_json(folder/"document-after.json", document)
    return {"content_pages": len(state.frames), "blocks": len(plan["blocks"]), "tables": len(state.tables),
            "hyperlinks": links, "text_sha256": fingerprint(state.expected_text), "overset": False,
            "remaining_checks": ["Validation visuelle humaine des PNG: lisibilité et chevauchements.",
                                 "L'API n'expose pas toutes les définitions de styles ni tous les objets des parents: égalité exhaustive non prouvée.",
                                 "Cellules: texte exhaustif, style de base et homogénéité des attributs; runs internes non comparés exhaustivement.",
                                 "Polices: substitution Arial Medium vers Arial Regular approuvée; voir fonts-usage.json."]}