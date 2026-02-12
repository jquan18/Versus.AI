"""Quick MCP smoke test — run while the server is up."""
import httpx, json

BASE = "http://127.0.0.1:8000/mcp/"
HEADERS = {
    "Content-Type": "application/json",
    "Accept": "application/json, text/event-stream",
}


def rpc(session_id, method, params=None, id=1):
    h = {**HEADERS}
    if session_id:
        h["Mcp-Session-Id"] = session_id
    body = {"jsonrpc": "2.0", "id": id, "method": method}
    if params is not None:
        body["params"] = params
    r = httpx.post(BASE, json=body, headers=h, timeout=30)
    for line in r.text.split("\n"):
        if line.startswith("data: "):
            return json.loads(line[6:]), r.headers
    return None, r.headers


def call_tool(sid, name, args=None):
    data, _ = rpc(sid, "tools/call", {"name": name, "arguments": args or {}})
    content = data["result"]["content"][0]["text"]
    return json.loads(content)


# 1) Initialize
data, hdrs = rpc(None, "initialize", {
    "protocolVersion": "2024-11-05",
    "capabilities": {},
    "clientInfo": {"name": "manual-test", "version": "1.0"},
})
sid = hdrs["mcp-session-id"]
print(f"Session: {sid}")
print(f"Server:  {data['result']['serverInfo']}\n")

# Send initialized notification
httpx.post(BASE, json={"jsonrpc": "2.0", "method": "notifications/initialized"},
           headers={**HEADERS, "Mcp-Session-Id": sid})

# 2) List tools
data, _ = rpc(sid, "tools/list", {}, id=2)
tools = data["result"]["tools"]
print(f"Tools ({len(tools)}):")
for t in tools:
    print(f"  {t['name']}")
print()

# 3) Call each safe tool
print("=== health_check ===")
print(json.dumps(call_tool(sid, "health_check"), indent=2))

print("\n=== list_personas ===")
result = call_tool(sid, "list_personas")
print(f"Count: {result['count']}")
for p in result["personas"]:
    print(f"  {p['id']} | {p['name']} | age {p['age']} | {p['archetype']}")

print("\n=== get_persona (first one) ===")
if result["personas"]:
    pid = result["personas"][0]["id"]
    print(json.dumps(call_tool(sid, "get_persona", {"persona_id": pid}), indent=2))

print("\n=== get_issue_trends ===")
print(json.dumps(call_tool(sid, "get_issue_trends", {"days_back": 7}), indent=2))

print("\n=== list_issues ===")
result = call_tool(sid, "list_issues", {"limit": 3})
print(f"Count: {result['count']}")

print("\n=== get_recurring_issues ===")
print(json.dumps(call_tool(sid, "get_recurring_issues"), indent=2))

print("\n=== list_test_schedules ===")
print(json.dumps(call_tool(sid, "list_test_schedules"), indent=2))

print("\n=== get_captcha_providers ===")
result = call_tool(sid, "get_captcha_providers")
print(f"Providers: {result['count']}")
for p in result["providers"]:
    print(f"  {p['name']} | healthy: {p['healthy']} | solves: {p['total_solves']}")

print("\n--- All read-only tools passed! ---")
