#!/bin/bash
# usage: law.sh list | law.sh TOOL 'JSONARGS'
if [ "$1" = "list" ]; then BODY='{"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}'
else BODY=$(python3 -I -c 'import json,sys; print(json.dumps({"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":sys.argv[1],"arguments":json.loads(sys.argv[2])}}))' "$1" "$2"); fi
curl -s -m 90 -X POST https://mcp.gomdori.app/law -H "Content-Type: application/json" -H "Accept: application/json, text/event-stream" -d "$BODY" | python3 -I -c '
import json,sys
b=sys.stdin.read()
if "data:" in b[:50]: b="\n".join(l[5:] for l in b.splitlines() if l.startswith("data:"))
r=json.loads(b)
if "error" in r: print(r["error"]); sys.exit()
res=r["result"]
if "tools" in res:
  for t in res["tools"]: print(t["name"],"|",t["description"][:120].replace("\n"," "),"|",list(t["inputSchema"].get("properties",{}).keys()))
else:
  for c in res.get("content",[]): print(c.get("text",""))'
