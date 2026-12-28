"""API HTTP mínima (stdlib) para o n8n chamar. Rode: python3 src/api.py"""
import json
from http.server import BaseHTTPRequestHandler, HTTPServer

from agent import Agent, parse_whatsapp_webhook

agent = Agent()


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        payload = json.loads(self.rfile.read(length) or b"{}")
        results = [agent.handle_message(m["id"], m["phone"], m["text"])
                   for m in parse_whatsapp_webhook(payload)]
        body = json.dumps({"results": results}, ensure_ascii=False).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    print("Agente ouvindo em http://localhost:8000/agent/message")
    HTTPServer(("127.0.0.1", 8000), Handler).serve_forever()
