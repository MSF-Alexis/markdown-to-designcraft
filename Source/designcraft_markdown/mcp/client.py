import json
from .transport import StdioTransport
from ..errors import require


def command(name, /, **params):
    return {"command": name, "params": params}


def select(story, start, end=None):
    return command("text.select", story=story, anchor=start, focus=start if end is None else end)


def escape_dollars(value):
    if isinstance(value, str): return value.replace("$", "$$")
    if isinstance(value, list): return [escape_dollars(v) for v in value]
    if isinstance(value, dict): return {k: escape_dollars(v) for k, v in value.items()}
    return value


class MCPClient:
    def __init__(self, command_line, folder, timeout=120):
        self.transport = StdioTransport(command_line, folder, timeout)
        self.folder = folder
        self.tools, self.commands = {}, {}

    def __enter__(self):
        self.transport.__enter__()
        self.journal = (self.folder / "mcp-journal.jsonl").open("w", encoding="utf-8")
        try:
            self.transport.request("initialize", {
                "protocolVersion": "2025-03-26", "capabilities": {},
                "clientInfo": {"name": "markdown-to-design-craft", "version": "0.2.0"}})
            self.transport.notify("notifications/initialized", {})
            cursor = None
            while True:
                result = self.transport.request("tools/list", {"cursor": cursor} if cursor else {})
                self.tools.update({tool["name"]: tool for tool in result["tools"]})
                cursor = result.get("nextCursor")
                if not cursor: break
            return self
        except BaseException:
            self.__exit__(None, None, None); raise

    def __exit__(self, *exc):
        try: self.transport.__exit__(*exc)
        finally: self.journal.close()

    def call(self, tool, arguments=None):
        require(tool in self.tools, f"Outil MCP absent: {tool}")
        arguments = arguments or {}
        result = self.transport.request("tools/call", {"name": tool, "arguments": arguments})
        texts = [part["text"] for part in result.get("content", []) if part.get("type") == "text"]
        self.journal.write(json.dumps({"tool": tool, "arguments": arguments, "text": texts,
                                     "isError": result.get("isError", False)}, ensure_ascii=False) + "\n")
        self.journal.flush()
        require(not result.get("isError"), f"Échec {tool}: {' '.join(texts)}. Aucun nouvel essai automatique.")
        if texts:
            try: return json.loads(texts[-1])
            except ValueError: return texts[-1]
        return result.get("structuredContent")

    def discover_commands(self):
        result = self.call("list_commands")
        items = result
        if isinstance(result, dict):
            for key in ("commands", "items", "result"):
                if isinstance(result.get(key), list):
                    items = result[key]
                    break
        require(
            isinstance(items, list) and all(isinstance(c, dict) and "id" in c for c in items),
            "Format list_commands inattendu: type=%s, clés=%s"
            % (type(result).__name__, sorted(result)[:10] if isinstance(result, dict) else "-"),
        )
        self.commands = {c["id"]: c for c in items}

    def execute(self, name, params=None):
        require(name in self.commands, f"Commande indisponible: {name}")
        return self.call("execute", {"command": name, "params": params or {}})

    def batch(self, steps):
        values = []
        for start in range(0, len(steps), 80):
            chunk = steps[start:start+80]
            require(all(s["command"] in self.commands for s in chunk), "Commande de batch indisponible")
            result = self.call("batch", {"commands": escape_dollars(chunk)})
            require("failedIndex" not in result and result.get("completed") == len(chunk), f"Batch incomplet: {result}")
            values.extend(result["results"])
        return values
