"""One application-owned stdio MCP server, backed by the active turn's socket."""

import json
import os
from pathlib import Path
import socket
import socketserver
import sys
import threading

from .file_tools import tool_definitions

MAX_MESSAGE = 1024 * 1024


class FileBridge:
    def __init__(self, directory, files):
        import uuid
        directory = Path(directory)
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        # Linux Unix socket paths are limited to 108 bytes.
        self.path = str(directory / ("f-" + uuid.uuid4().hex[:16] + ".sock"))
        if len(self.path.encode()) > 103:
            raise ValueError("Application state path is too long for file-tool sockets.")

        class Handler(socketserver.StreamRequestHandler):
            def handle(self):
                try:
                    raw = self.rfile.readline(MAX_MESSAGE + 1)
                    if len(raw) > MAX_MESSAGE:
                        raise ValueError("File request too large.")
                    request = json.loads(raw)
                    result = files.dispatch(request["name"], request["arguments"])
                    reply = {"result": result}
                except Exception as exc:
                    reply = {"error": str(exc)[:1000]}
                self.wfile.write((json.dumps(reply, ensure_ascii=False) + "\n").encode())

        class Server(socketserver.ThreadingUnixStreamServer):
            daemon_threads = True
        self.server = Server(self.path, Handler)
        os.chmod(self.path, 0o600)
        self.thread = threading.Thread(target=lambda: self.server.serve_forever(poll_interval=.05), daemon=True)
        self.thread.start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=1)
        Path(self.path).unlink(missing_ok=True)


def main():
    for raw in sys.stdin:
        request = {}
        try:
            if len(raw) > MAX_MESSAGE:
                raise ValueError("MCP request exceeded its bound.")
            request = json.loads(raw)
            method = request.get("method")
            if "id" not in request:
                continue
            if method == "initialize":
                result = {"protocolVersion": request["params"].get("protocolVersion", "2024-11-05"),
                          "capabilities": {"tools": {}}, "serverInfo": {"name": "qode_files", "version": "1.0"}}
            elif method == "ping":
                result = {}
            elif method == "tools/list":
                result = {"tools": tool_definitions()}
            elif method == "tools/call":
                params = request["params"]
                with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
                    connection.settimeout(3)
                    connection.connect(os.environ["QODE_FILE_SOCKET"])
                    connection.sendall((json.dumps({"name": params["name"], "arguments": params.get("arguments", {})}) + "\n").encode())
                    with connection.makefile("rb") as stream:
                        reply = json.loads(stream.readline(MAX_MESSAGE))
                result = {"content": [{"type": "text", "text": json.dumps(reply.get("result", reply), ensure_ascii=False)}],
                          "isError": "error" in reply}
            else:
                raise ValueError("Unsupported MCP method.")
            response = {"jsonrpc": "2.0", "id": request["id"], "result": result}
        except Exception as exc:
            response = {"jsonrpc": "2.0", "id": request.get("id"), "error": {"code": -32602, "message": str(exc)[:1000]}}
        print(json.dumps(response, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
