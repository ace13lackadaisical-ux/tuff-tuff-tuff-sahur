"""
server.py — the "web server" that ties everything together.

Think of it as a receptionist:
    - When your browser asks for the web page, it hands over the HTML/CSS/JS files.
    - When the web page sends text to be analyzed, it passes that to analyser.py
      and sends the result back.

It uses only Python's built-in http.server, so there are no extra packages to install.
"""

import json   # to read the incoming JSON and write the outgoing JSON
import os     # to read env vars / build file paths
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer  # built-in web server

# Import the "brain" functions from analyser.py
from analyser import ask_ai, scan

# Folder where our web files (index.html, style.css, app.js) live
WEB_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")

# Tell the browser what kind of file each extension is, so it renders correctly
CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json; charset=utf-8",
}


# EXPLAINER: This class handles ONE incoming request at a time.
# Python's server calls do_GET() for page loads and do_POST() for form/API submissions.
class Handler(BaseHTTPRequestHandler):
    # Helper: send a response with a status code (200 = ok, 404 = not found, etc.)
    def _send(self, status, body, content_type="application/json; charset=utf-8"):
        if isinstance(body, str):
            body = body.encode("utf-8")          # HTTP sends bytes, so encode text first
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)                   # actually write the bytes out

    # EXPLAINER: Runs when the browser requests a file (e.g. the page or its assets).
    def do_GET(self):
        path = self.path.split("?", 1)[0]        # strip any "?query" part from the URL
        if path == "/":
            path = "/index.html"                 # visiting the root serves the main page
        file_path = os.path.join(WEB_DIR, path.lstrip("/"))

        # SECURITY: make sure the requested file is really inside WEB_DIR
        # (this blocks tricks like ../../etc/passwd)
        if not os.path.abspath(file_path).startswith(WEB_DIR) or not os.path.isfile(file_path):
            self._send(404, json.dumps({"error": "not found"}))
            return

        ext = os.path.splitext(file_path)[1]     # like ".css", ".js"
        with open(file_path, "rb") as f:         # "rb" = read as bytes
            data = f.read()
        self._send(200, data, CONTENT_TYPES.get(ext, "application/octet-stream"))

    # EXPLAINER: Runs when the page sends text to be analyzed at POST /analyze.
    def do_POST(self):
        if self.path.split("?", 1)[0] != "/analyze":
            self._send(404, json.dumps({"error": "not found"}))
            return

        # Read the request body (the JSON the browser sent)
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length)
        try:
            payload = json.loads(raw or b"{}")
        except json.JSONDecodeError:
            self._send(400, json.dumps({"error": "invalid JSON"}))   # 400 = bad request
            return

        text = (payload.get("text") or "").strip()
        if not text:
            self._send(400, json.dumps({"error": "no text provided"}))
            return

        # Do the actual privacy analysis using analyser.py
        try:
            ai_result = ask_ai(text)             # step 1: ask the AI for risky sentences
            result = scan(text, ai_result)       # step 2: verify + score them
        except Exception as error:
            self._send(500, json.dumps({"error": str(error)}))       # 500 = server error
            return

        self._send(200, json.dumps(result))      # 200 = success, send the result back


# EXPLAINER: Start the server and keep it running forever, listening for requests.
def main():
    port = int(os.getenv("PORT", "8000"))        # default port 8000 (override with PORT env var)
    server = ThreadingHTTPServer(("0.0.0.0", port), Handler)  # 0.0.0.0 = accept local connections
    print(f"Serving on http://localhost:{port}")
    server.serve_forever()                       # loop forever, handling requests


# EXPLAINER: Only run main() if this file is executed directly
# (python server.py). If it's imported elsewhere, this block is skipped.
if __name__ == "__main__":
    main()