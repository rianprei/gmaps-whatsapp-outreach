"""Cliente CDP minimo para controlar abas do Chromium/Brave local (porta 9222)."""
import base64
import json
import os
import sys
import urllib.request

from websockets.sync.client import connect

PORT = int(os.environ.get("CDP_PORT", "9222"))


def tab_ws(match="web.whatsapp.com"):
    tabs = json.load(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json"))
    for t in tabs:
        if t["type"] == "page" and match in t["url"]:
            return t["webSocketDebuggerUrl"]
    raise SystemExit(f"aba com '{match}' nao encontrada na porta {PORT}")


class Tab:
    def __init__(self, match="web.whatsapp.com"):
        self.ws = connect(tab_ws(match), max_size=50_000_000, open_timeout=10)
        self.i = 0

    def cmd(self, method, **params):
        self.i += 1
        self.ws.send(json.dumps({"id": self.i, "method": method, "params": params}))
        while True:
            m = json.loads(self.ws.recv(timeout=60))
            if m.get("id") == self.i:
                if "error" in m:
                    raise RuntimeError(m["error"])
                return m.get("result", {})

    def js(self, expr):
        r = self.cmd("Runtime.evaluate", expression=expr, returnByValue=True, awaitPromise=True)
        if "exceptionDetails" in r:
            raise RuntimeError(r["exceptionDetails"].get("exception", {}).get("description", r["exceptionDetails"]))
        return r["result"].get("value")

    def shot(self, path):
        d = self.cmd("Page.captureScreenshot", format="png")["data"]
        with open(path, "wb") as f:
            f.write(base64.b64decode(d))
        return path

    def close(self):
        self.ws.close()


if __name__ == "__main__":
    t = Tab()
    try:
        print(t.js(sys.argv[1]) if len(sys.argv) > 1 else t.js("document.title"))
    finally:
        t.close()
