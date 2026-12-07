from ..files import utf8_len
from ..mcp import command, select


def apply_styles(client, config, plan, state):
    sid = state.main_story
    steps = [select(sid, 0, utf8_len(state.expected_text)),
             command("style.paragraph.apply", name=config["body_style"], clearOverrides=True),
             command("style.character.apply", name="[None]", clearOverrides=True)]
    for block in plan["blocks"]:
        steps += [select(sid, block["start"]), command("style.paragraph.apply", name=block["style"], clearOverrides=True)]
    client.batch(steps)
    steps = []
    for block in plan["blocks"]:
        item = block.get("list")
        if item:
            steps += [select(sid, block["start"]), command("list."+item["kind"], on=True)]
            attributes = {"leftIndent": 18*item["depth"], "firstLineIndent": -18}
            if item["kind"] == "numbers": attributes["startAt"] = item["number"]
            steps.append(command("type.para", attrs=attributes))
        for run in block["runs"]:
            if not run["style"] and not run["url"]: continue
            steps.append(select(sid, block["start"]+run["start"], block["start"]+run["end"]))
            if run["style"]: steps.append(command("style.character.apply", name=run["style"], clearOverrides=True))
            if run["url"]: steps.append(command("hyperlink.create", url=run["url"]))
    client.batch(steps)
    for table in state.tables:
        client.batch([command("table.select", story=table["story"], table=table["table"], what="table"),
                      command("style.paragraph.apply", name=config["body_style"], clearOverrides=True),
                      command("style.character.apply", name="[None]", clearOverrides=True)])
