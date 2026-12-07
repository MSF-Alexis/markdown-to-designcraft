import os
from ..errors import require
from ..files import write_json
from .state import pages, stable_story
from .fonts import unresolved_fonts

BASE_COMMANDS = {
    "frame.create", "text.thread", "text.unthread", "text.select", "story.replaceRange",
    "style.paragraph.apply", "style.character.apply", "layout.pages.insert", "layout.pages.delete",
    "type.selectionAttrs", "font.list", "hyperlink.create", "hyperlink.list", "preflight.run"
}
TABLE_COMMANDS = {"table.insert", "table.setCell", "table.select", "table.get", "table.goToRow",
                  "anchored.insert", "anchored.resize", "anchored.list"}


def prepare(client, settings, plan, state, folder, replace_body=False):
    client.discover_commands()
    required = set(BASE_COMMANDS)
    if any(b["kind"] == "table" for b in plan["blocks"]): required |= TABLE_COMMANDS
    if any(b.get("list") for b in plan["blocks"]): required |= {"list.bullets", "list.numbers", "type.para"}
    require(required <= client.commands.keys(), f"Commandes absentes: {sorted(required-client.commands.keys())}")
    write_json(folder/"capabilities.json", {key: client.commands[key] for key in sorted(required)})
    document = client.call("inspect_document")
    actual = os.path.normcase(os.path.abspath(document.get("path") or ""))
    require(document.get("path") and actual == os.path.normcase(str(settings.target)), "Le document actif n'est pas le modèle configuré; ouvrir ce modèle dans DesignCraft")
    require(not document["dirty"], "Document non enregistré: enregistrer ou annuler manuellement les changements")
    require(document["pageCount"] == 1 or replace_body, "Le modèle contient déjà du contenu: --replace-body est nécessaire pour le remplacer")
    require(pages(document)[0][1].get("parent") is None, "Couverture avec parent: inspection humaine requise")
    config = settings.styles
    require(any(p["label"] == config["parent"] for p in document["parents"]), "Gabarit configuré absent")
    layer = next((v for v in document["layers"] if v["id"] == document["activeLayer"]), None)
    require(layer and not layer.get("locked") and layer.get("visible", True), "Calque actif verrouillé ou masqué")
    paragraph_styles = {b["style"] for b in plan["blocks"]}
    character_styles = {r["style"] for b in plan["blocks"] for r in b["runs"] if r["style"]} | {"[None]"}
    require(paragraph_styles <= set(document["paragraphStyles"]), f"Styles de paragraphe absents: {paragraph_styles-set(document['paragraphStyles'])}")
    require(character_styles <= set(document["characterStyles"]), f"Styles de caractère absents: {character_styles-set(document['characterStyles'])}")
    cover = next(s for s in document["spreads"] if any(p["index"] == 0 for p in s["pages"]))
    require(len(cover["pages"]) == 1, "Couverture sur une planche partagée: cas non pris en charge")
    identifiers, story_ids = set(), set()
    def walk(items):
        for item in items:
            identifiers.add(item["id"])
            if "story" in item: story_ids.add(item["story"])
            walk(item.get("children", []))
    walk(cover["items"])
    state.cover_stories = {sid: stable_story(client.call("get_story", {"story": sid})) for sid in story_ids}
    for story in state.cover_stories.values():
        require(set(story["frames"]) <= identifiers, "Une histoire relie couverture et contenu: remplacement refusé")
    fonts = client.execute("font.list")
    write_json(folder/"fonts-before.json", fonts)
    needs = set()
    if "Sous-Titre Niv.2 Bleu Clair" in paragraph_styles: needs.add(("SansSerifBldFLF", "Regular"))
    if "Titre Chapitre" in paragraph_styles or any(s.startswith("Mot en gras") for s in character_styles): needs.add(("Arial", "Medium"))
    for family, variant in needs:
        entries = [f for f in fonts if f.get("family") == family and f.get("style") == variant]
        require(entries and not unresolved_fonts(entries, False), f"Police non confirmée/substitution non approuvée: {family} {variant}")
    require(not unresolved_fonts(fonts), "Une police utilisée manque; voir fonts-before.json")
    state.initial, state.cover_spread = document, cover
    write_json(folder/"document-before.json", document)
