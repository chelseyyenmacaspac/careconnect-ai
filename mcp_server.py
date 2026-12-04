#!/usr/bin/env python3
"""
CareConnect MCP Server - stdio (for VS Code) or HTTP (like the class weather server)

Serves CareConnect's hospital IT tools (synthetic data only) through the Model Context
Protocol. Any MCP client can discover and call them: VS Code agent mode, Claude, or
CareConnect's own agents. Built from the class weather MCP server example.

Run:
  python mcp_server.py --stdio --caller S-2003      # VS Code launches it this way (see .vscode/mcp.json)
  python mcp_server.py --port 8080                  # HTTP, like the weather server
"""

import argparse
import json
import logging
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any, Dict, Optional

from careconnect import rag
from careconnect.safety import redact
from careconnect.tools import NotAllowed, ToolError, hospital_it

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', stream=sys.stderr)
logger = logging.getLogger("careconnect-mcp")

PROTOCOL_VERSION = "2025-06-18"


def _schema(props: Dict[str, Any], required=()) -> Dict[str, Any]:
    return {"type": "object", "properties": props, "required": list(required)}


S = {"type": "string"}

# name -> (description, input schema, read_only)
TOOLS = {
    "search_it_guide": (
        "Search the hospital IT guide (synthetic). Returns matching sections with sources and similarity scores.",
        _schema({"query": {**S, "description": "The IT problem in plain words"},
                 "top_k": {"type": "integer", "description": "How many results (1-5)", "default": 3}}, ["query"]), True),
    "check_system_status": (
        "Status of hospital systems: ehr, staff_wifi, guest_wifi, vpn, mfa, check_in_kiosks, patient_portal, telehealth_video.",
        _schema({"system": {**S, "description": "Optional system name; leave out for all"}}), True),
    "check_printer": ("Status and queue of a printer, e.g. 4W-LBL-02.", _schema({"printer": S}, ["printer"]), True),
    "analyze_logs": ("Summarize a device log: error count and likely cause. Devices: 4W-LBL-02, NS-FD-01, SH-4471, WOW-412, 4W-AP-07.",
                     _schema({"device": S}, ["device"]), True),
    "create_ticket": (
        "Create an IT ticket. Do not include patient information; identifiers are removed automatically.",
        _schema({"category": S, "priority": {**S, "enum": ["P1", "P2", "P3", "P4"]},
                 "queue": {**S, "enum": ["IT Help Desk", "Network Team", "IT Security", "Service Catalog", "On-call IT (emergency)"]},
                 "summary": S}, ["category", "priority", "queue", "summary"]), False),
    "get_ticket": ("Get one ticket by ID, e.g. IT-1001.", _schema({"ticket_id": S}, ["ticket_id"]), True),
    "list_open_tickets": ("List open tickets (IT analysts only). Optional priority filter.",
                          _schema({"priority": {**S, "enum": ["P1", "P2", "P3", "P4"]}}), True),
}


class CareConnectMCPServer:
    """MCP Server for CareConnect hospital IT support"""

    def __init__(self, caller_id: str):
        # In production the caller identity comes from hospital sign-on (OAuth) on the MCP session.
        # For the class demo it is set at startup (default S-2003, Priya the IT analyst).
        self.caller_id = caller_id
        self.it = hospital_it()
        self.server_info = {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": "careconnect-mcp-server", "version": "2.0.0"},
            "instructions": "Synthetic hospital IT help desk. Never include patient information. Confirm write actions with the user.",
        }

    # ------------------------------------------------------------------ MCP
    def handle_initialize(self, params: Dict[str, Any]) -> Dict[str, Any]:
        logger.info("Handling initialize request from %s", params.get("clientInfo", {}).get("name", "client"))
        return self.server_info

    def handle_list_tools(self, params: Dict[str, Any]) -> Dict[str, Any]:
        logger.info("Handling tools/list request")
        return {"tools": [
            {"name": n, "description": d, "inputSchema": schema,
             "annotations": {"readOnlyHint": ro, "destructiveHint": False, "idempotentHint": True}}
            for n, (d, schema, ro) in TOOLS.items()]}

    def handle_call_tool(self, params: Dict[str, Any]) -> Dict[str, Any]:
        tool_name = params.get("name")
        arguments = params.get("arguments", {}) or {}
        logger.info("Handling tools/call request for: %s", tool_name)
        if tool_name not in TOOLS:
            return self._error(f"Unknown tool: {tool_name}")
        missing = [r for r in TOOLS[tool_name][1]["required"] if not arguments.get(r)]
        if missing:
            return self._error(f"Missing required parameter(s): {', '.join(missing)}")
        try:
            return self._ok(self._dispatch(tool_name, arguments))
        except NotAllowed as e:
            return self._error(f"Not authorized: {e}")
        except ToolError as e:
            return self._error(str(e))
        except Exception as e:
            logger.error("Error in %s: %s", tool_name, e, exc_info=True)
            return self._error(f"Internal error in {tool_name}")

    def _dispatch(self, name: str, a: Dict[str, Any]) -> Any:
        it, me = self.it, self.caller_id
        if name == "search_it_guide":
            hits = rag.retrieve(a["query"], k=max(1, min(5, int(a.get("top_k", 3)))))
            return [{"source": h.chunk.doc, "section": h.chunk.section, "score": round(h.score, 3), "text": h.chunk.text} for h in hits]
        if name == "check_system_status":
            return it.check_system_status(a.get("system"))
        if name == "check_printer":
            return it.check_printer(a["printer"])
        if name == "analyze_logs":
            return it.analyze_logs(a["device"])
        if name == "create_ticket":
            summary, _ = redact(a["summary"])
            return it.create_ticket(a["category"], a["priority"], a["queue"], summary, me, key=f"mcp:{me}:{summary[:40]}")
        if name == "get_ticket":
            return it.get_ticket(a["ticket_id"], requester=me)
        if name == "list_open_tickets":
            return it.list_open_tickets(requester=me, priority=a.get("priority"))
        raise ToolError(f"Unknown tool: {name}")

    @staticmethod
    def _ok(data: Any) -> Dict[str, Any]:
        return {"content": [{"type": "text", "text": json.dumps(data, indent=2)}]}

    @staticmethod
    def _error(msg: str) -> Dict[str, Any]:
        return {"content": [{"type": "text", "text": json.dumps({"error": msg})}], "isError": True}

    def handle_request(self, request: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Handle one JSON-RPC message. Returns None for notifications."""
        method = request.get("method")
        params = request.get("params", {}) or {}
        request_id = request.get("id")
        logger.info("Processing request - method: %s, id: %s", method, request_id)

        if request_id is None:  # notification, e.g. notifications/initialized
            return None
        try:
            if method == "initialize":
                result = self.handle_initialize(params)
            elif method == "tools/list":
                result = self.handle_list_tools(params)
            elif method == "tools/call":
                result = self.handle_call_tool(params)
            elif method == "ping":
                result = {}
            else:
                return {"jsonrpc": "2.0", "id": request_id,
                        "error": {"code": -32601, "message": f"Method not found: {method}"}}
            return {"jsonrpc": "2.0", "id": request_id, "result": result}
        except Exception as e:
            logger.error("Error handling request: %s", e, exc_info=True)
            return {"jsonrpc": "2.0", "id": request_id, "error": {"code": -32603, "message": f"Internal error: {e}"}}


# ---------------------------------------------------------------- transports
def serve_stdio(mcp: CareConnectMCPServer) -> int:
    logger.info("CareConnect MCP Server on stdio (caller %s)", mcp.caller_id)
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            resp = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}
        else:
            resp = mcp.handle_request(req)
        if resp is not None:
            sys.stdout.write(json.dumps(resp) + "\n")
            sys.stdout.flush()
    return 0


class MCPHTTPHandler(BaseHTTPRequestHandler):
    """HTTP handler for MCP requests (single JSON response per POST)"""

    def log_message(self, format, *args):
        logger.info("%s - %s" % (self.address_string(), format % args))

    def do_POST(self):
        try:
            body = self.rfile.read(int(self.headers.get('Content-Length', 0)))
            request = json.loads(body.decode('utf-8'))
            response = self.server.mcp_server.handle_request(request)
            if response is None:  # notification accepted
                self.send_response(202)
                self.end_headers()
                return
            out = json.dumps(response).encode('utf-8')
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(out)))
            self.end_headers()
            self.wfile.write(out)
        except json.JSONDecodeError:
            self.send_error(400, "Invalid JSON")
        except Exception as e:
            logger.error("Error processing request: %s", e, exc_info=True)
            self.send_error(500, "Internal Server Error")


class ThreadedHTTPServer(HTTPServer):
    def __init__(self, server_address, handler, mcp_server):
        super().__init__(server_address, handler)
        self.mcp_server = mcp_server

    def process_request(self, request, client_address):
        threading.Thread(target=self._run, args=(request, client_address), daemon=True).start()

    def _run(self, request, client_address):
        try:
            self.finish_request(request, client_address)
        except Exception:
            self.handle_error(request, client_address)
        finally:
            self.shutdown_request(request)


def main():
    p = argparse.ArgumentParser(description='CareConnect MCP Server (synthetic hospital IT)')
    p.add_argument('--stdio', action='store_true', help='Use stdio transport (for VS Code / Claude Desktop)')
    p.add_argument('--caller', default='S-2003', help='Synthetic caller for this session (default S-2003, IT analyst)')
    p.add_argument('--host', default='localhost', help='HTTP host (default: localhost; do not expose publicly)')
    p.add_argument('--port', type=int, default=8080, help='HTTP port (default: 8080)')
    p.add_argument('--debug', action='store_true')
    args = p.parse_args()
    if args.debug:
        logging.getLogger().setLevel(logging.DEBUG)

    mcp = CareConnectMCPServer(args.caller)
    if args.stdio:
        return serve_stdio(mcp)
    httpd = ThreadedHTTPServer((args.host, args.port), MCPHTTPHandler, mcp)
    logger.info("CareConnect MCP Server on http://%s:%s/mcp (caller %s). Ctrl+C to stop.", args.host, args.port, args.caller)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        httpd.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
