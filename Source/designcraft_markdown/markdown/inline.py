from ..files import utf8_len

OBJECT_MARK = "\ue00e"
PLACEHOLDER = "\ufffd"


def parse_inline(tokens, config, issues, line):
    texts, runs, emphasis, links = [], [], [], []
    position = 0
    for token in tokens or []:
        kind = token.type
        if kind in ("strong_open", "em_open"):
            emphasis.append(kind.removesuffix("_open")); continue
        if kind in ("strong_close", "em_close"):
            if emphasis: emphasis.pop()
            continue
        if kind == "link_open":
            url = token.attrGet("href") or ""
            if not url.lower().startswith(("https://", "http://", "mailto:")):
                issues.append(f"Ligne {line}: destination non prise en charge: {url}")
            links.append(url); continue
        if kind == "link_close":
            if links: links.pop()
            continue
        if kind == "softbreak": text = " "
        elif kind == "hardbreak": text = "\u2028"
        elif kind in ("text", "code_inline"): text = token.content
        else:
            issues.append(f"Ligne {line}: élément inline non approuvé: {kind}"); continue
        key = "strong_em" if "strong" in emphasis and "em" in emphasis else "strong" if "strong" in emphasis else "em" if "em" in emphasis else None
        if kind == "code_inline":
            if key: issues.append(f"Ligne {line}: code dans une emphase: correspondance spécifique requise")
            key = "inline_code"
        style = config["character_styles"].get(key) if key else None
        if key and not style:
            issues.append(f"Ligne {line}: character_styles.{key} à renseigner")
        size = utf8_len(text)
        if size:
            texts.append(text)
            runs.append({"start": position, "end": position + size, "style": style, "url": links[-1] if links else None})
            position += size
    return "".join(texts), runs
