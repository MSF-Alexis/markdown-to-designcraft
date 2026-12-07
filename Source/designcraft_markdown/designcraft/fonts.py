def unresolved_fonts(fonts, used_only=True):
    problems = []
    for font in fonts:
        if used_only and font.get("inStylesOnly", False): continue
        bad = font.get("missing", False) or font.get("styleMissing", False)
        approved = (font.get("family", "").casefold() == "arial"
                    and font.get("style", "").casefold() == "medium"
                    and font.get("resolvedFamily", "").casefold() == "arial"
                    and font.get("resolvedStyle", "").casefold() == "regular")
        if bad and not approved: problems.append(font)
    return problems
