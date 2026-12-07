import json
import queue
import subprocess
import threading
import time
from ..errors import ProjectError, require


class StdioTransport:
    """Une seule requête en vol; jamais de nouvel essai automatique."""

    def __init__(self, command, folder, timeout=120):
        self.command, self.folder, self.timeout = command, folder, timeout
        self.sequence = 0
        self.messages = queue.Queue()

    def __enter__(self):
        self.stderr = (self.folder / "mcp-stderr.log").open("w", encoding="utf-8")
        try:
            self.process = subprocess.Popen(self.command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.stderr)
        except BaseException:
            self.stderr.close(); raise
        def read():
            try:
                for line in self.process.stdout: self.messages.put(line)
            finally: self.messages.put(None)
        self.reader = threading.Thread(target=read, daemon=True)
        self.reader.start()
        return self

    def __exit__(self, *exc):
        try:
            self.process.stdin.close()
            try: self.process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.process.terminate()
                try: self.process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    self.process.kill(); self.process.wait()
        finally:
            self.reader.join(timeout=2)
            self.process.stdout.close()
            self.stderr.close()

    def send(self, value):
        self.process.stdin.write((json.dumps(value, ensure_ascii=False) + "\n").encode("utf-8"))
        self.process.stdin.flush()

    def notify(self, method, params):
        self.send({"jsonrpc": "2.0", "method": method, "params": params})

    def request(self, method, params):
        self.sequence += 1; identifier = self.sequence
        self.send({"jsonrpc": "2.0", "id": identifier, "method": method, "params": params})
        deadline = time.monotonic() + self.timeout
        while True:
            remaining = deadline - time.monotonic()
            require(remaining > 0, f"Délai MCP dépassé: {method}. État potentiellement modifié; ne pas relancer à l'aveugle.")
            try: raw = self.messages.get(timeout=remaining)
            except queue.Empty: raise ProjectError(f"Délai MCP dépassé: {method}; vérifier l'application avant toute reprise.")
            require(raw is not None, f"Serveur arrêté pendant {method}; voir mcp-stderr.log")
            try: response = json.loads(raw)
            except (ValueError, UnicodeDecodeError): raise ProjectError("stdout du serveur MCP n'est pas du JSON")
            if "method" in response:
                if "id" in response:
                    reply = {"jsonrpc": "2.0", "id": response["id"]}
                    if response["method"] == "ping": reply["result"] = {}
                    else: reply["error"] = {"code": -32601, "message": "Unsupported client method"}
                    self.send(reply)
                continue
            require(response.get("id") == identifier, "Réponse MCP avec identifiant inattendu")
            require("error" not in response, f"Erreur JSON-RPC: {response.get('error')}")
            return response["result"]
