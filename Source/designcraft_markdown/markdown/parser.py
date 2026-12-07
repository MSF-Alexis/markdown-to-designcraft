from markdown_it import MarkdownIt
from ..errors import require
from ..files import utf8_len
from .inline import OBJECT_MARK, PLACEHOLDER, parse_inline


def table_block(tokens, index, config, issues, line):
    plain = config.get("ignore_rich_table_cells", False)
    rows, row = [], None
    cursor = index + 1
    while cursor < len(tokens) and tokens[cursor].type != "table_close":
        token = tokens[cursor]
        if token.type == "tr_open":
            row = []
        elif token.type in ("th_open", "td_open") and token.attrGet("style") and not plain:
            issues.append(f"Ligne {line}: alignement de colonne non approuvé")
        elif token.type == "inline":
            cell_issues = [] if plain else issues
            text, runs = parse_inline(token.children, config, cell_issues, line)
            if not plain and any(r["style"] or r["url"] for r in runs):
                issues.append(f"Ligne {line}: cellules enrichies non prises en charge")
            row.append(text)
        elif token.type == "tr_close":
            rows.append(row)
        cursor += 1
    if len(rows) < 2:
        issues.append(f"Ligne {line}: tableau sans ligne de corps non pris en charge")
    if rows and (len(rows) > 501 or len(rows[0]) > 200):
        issues.append(f"Ligne {line}: dimensions de tableau hors limites")
    return {"kind": "table", "line": line, "rows": rows, "text": PLACEHOLDER,
            "runs": [], "style": config["body_style"], "list": None}, cursor


def parse_markdown(source, config):
    tokens = MarkdownIt("commonmark", {"html": True}).enable("table").parse(source)
    blocks, issues, headings, lists = [], [], [], []
    quote, index = 0, 0
    while index < len(tokens):
        token = tokens[index]; kind = token.type
        line = (token.map or [0])[0] + 1
        if kind == "blockquote_open": quote += 1
        elif kind == "blockquote_close": quote -= 1
        elif kind in ("bullet_list_open", "ordered_list_open"):
            lists.append({"kind": "numbers" if kind == "ordered_list_open" else "bullets",
                          "next": int(token.attrGet("start") or 1), "paragraphs": 0})
        elif kind in ("bullet_list_close", "ordered_list_close"): lists.pop()
        elif kind == "list_item_open": lists[-1]["paragraphs"] = 0
        elif kind in ("heading_open", "paragraph_open"):
            child = tokens[index+1]
            require(child.type == "inline", f"Structure Markdown inattendue ligne {line}")
            text, runs = parse_inline(child.children, config, issues, line)
            level = int(token.tag[1:]) if kind == "heading_open" else None
            style = config["heading_styles"].get(str(level)) if level else config["body_style"]
            if level:
                headings.append({"line": line, "level": level, "text": text, "style": style})
                if not style: issues.append(f"Ligne {line}: heading_styles.{level} à renseigner pour {text!r}")
            if quote:
                style = config.get("quote_style")
                if not style: issues.append(f"Ligne {line}: citation sans style approuvé")
            item = None
            if lists:
                current = lists[-1]; current["paragraphs"] += 1
                if current["paragraphs"] > 1:
                    issues.append(f"Ligne {line}: liste multiparagraphe non prise en charge")
                item = {"kind": current["kind"], "depth": len(lists), "number": current["next"]}
                current["next"] += 1
            blocks.append({"kind": "heading" if level else "paragraph", "line": line, "level": level,
                           "text": text, "runs": runs, "style": style, "list": item})
            index += 2
        elif kind in ("fence", "code_block"):
            if lists or quote: issues.append(f"Ligne {line}: code imbriqué non pris en charge")
            blocks.append({"kind": "code", "line": line, "text": token.content.replace("\n", "\u2028"),
                           "runs": [], "style": config["body_style"], "list": None})
        elif kind == "table_open":
            if lists or quote: issues.append(f"Ligne {line}: tableau imbriqué non pris en charge")
            block, index = table_block(tokens, index, config, issues, line); blocks.append(block)
        elif kind not in ("inline", "list_item_close"):
            issues.append(f"Ligne {line}: bloc non approuvé: {kind}")
        index += 1
    position = 0
    for block in blocks:
        texts = [block["text"]] if block["kind"] != "table" else [cell for row in block["rows"] for cell in row]
        if any(OBJECT_MARK in t or PLACEHOLDER in t for t in texts):
            issues.append(f"Ligne {block['line']}: caractère interne réservé dans la source")
        block["start"] = position
        block["end"] = position + utf8_len(block["text"])
        position = block["end"] + 1
    text = "\n".join(block["text"] for block in blocks)
    return {"blocks": blocks, "headings": headings, "issues": sorted(set(issues)),
            "text": text, "bytes": utf8_len(text)}
