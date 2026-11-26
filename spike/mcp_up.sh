#!/bin/sh
# Start the official Flagsmith MCP server (HTTP) next to the spike stack, on host port 8002.
docker rm -f gavelspike-mcp >/dev/null 2>&1
docker run -d --name gavelspike-mcp --network gavelspike_default \
  -e FLAGSMITH_API_URL=http://flagsmith:8000 -e MCP_SERVER_URL=http://127.0.0.1:8002 \
  -p 8002:8000 flagsmith/flagsmith-mcp:latest
sleep 8
docker logs --tail 15 gavelspike-mcp 2>&1
curl -s -o /dev/null -w "health %{http_code}\n" http://127.0.0.1:8002/health
docker stats --no-stream --format '{{.Name}} {{.MemUsage}}' gavelspike-mcp
