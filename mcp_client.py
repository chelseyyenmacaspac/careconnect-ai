#!/usr/bin/env python3
"""Tiny MCP client: starts mcp_server.py over stdio and shows the protocol step by step
(initialize, tools/list, tools/call). Good for a slide or the Q&A."""
import json
import subprocess
import sys
from pathlib import Path

server = Path(__file__).with_name("mcp_server.py")
caller = sys.argv[1] if len(sys.argv) > 1 else "S-2003"
proc = subprocess.Popen([sys.executable, str(server), "--stdio", "--caller", caller],
                        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)


def rpc(msg):
    proc.stdin.write(json.dumps(msg) + "\n")
    proc.stdin.flush()
    return json.loads(proc.stdout.readline()) if "id" in msg else None


info = rpc({"jsonrpc": "2.0", "id": 1, "method": "initialize",
            "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "demo"}}})
print("1. initialize ->", info["result"]["serverInfo"])
rpc({"jsonrpc": "2.0", "method": "notifications/initialized"})
tools = rpc({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})["result"]["tools"]
print("2. tools/list ->", [t["name"] for t in tools])
calls = [("analyze_logs", {"device": "4W-LBL-02"}),
         ("create_ticket", {"category": "printer", "priority": "P3", "queue": "IT Help Desk",
                            "summary": "Label printer 4W-LBL-02 still stalls after clearing queue"}),
         ("list_open_tickets", {"priority": "P3"})]
for i, (name, args) in enumerate(calls, start=3):
    r = rpc({"jsonrpc": "2.0", "id": i, "method": "tools/call", "params": {"name": name, "arguments": args}})["result"]
    print(f"{i}. tools/call {name} -> {'ERROR ' if r.get('isError') else ''}{r['content'][0]['text'][:260]}")
proc.stdin.close()
proc.wait()
