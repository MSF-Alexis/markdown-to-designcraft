def render_pages(client, state, folder, tables):
    pages = {state.frames[0]["page"], state.frames[-1]["page"]}
    for table in state.tables:
        row = tables.row(table, 1, "header")
        if row.get("page"): pages.add(row["page"]-1)
    for page in sorted(pages):
        client.call("export_png", {"page": page, "path": str(folder/f"page-{page+1:03}.png"), "scale": 1})
