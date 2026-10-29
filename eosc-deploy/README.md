# Deploying on OKD (EOSC EU Node)

Plain manifests, applied one at a time in the OKD web console
(Import YAML). No Secret, no volume.

| File | What it creates |
|---|---|
| [`deployment.yaml`](deployment.yaml) | the server, image pinned by digest via the Harbor `base/` proxy |
| [`service.yaml`](service.yaml) | ClusterIP on port 8080 |
| [`route.yaml`](route.yaml) | public Route, edge TLS, anonymous, rate-limited |

Apply in that order.

## Verify

The pod needs egress to `raw.githubusercontent.com`. From the pod's
Terminal tab (no curl in the image):

```sh
python -c "import requests; print(requests.head('https://raw.githubusercontent.com/dracor-org/dracor-textbook/main/docs/_toc.yml').status_code)"
# expect: 200
```

Then from outside:

```sh
HOST="https://<route-host>"
curl -s -X POST "$HOST/mcp" \
  -H 'Content-Type: application/json' \
  -H 'Accept: application/json, text/event-stream' \
  -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"probe","version":"1"}}}'
# expect: an event-stream with "serverInfo"
```

An MCP client takes `https://<route-host>/mcp` (Streamable HTTP; in
Claude Code `"type": "http"`).

## New image

Build both architectures and push, then put the new index digest into
`deployment.yaml`:

```sh
docker buildx build --platform linux/amd64,linux/arm64 \
  -t ingoboerner/dracor-textbook-mcp:<version> --push .
docker buildx imagetools inspect ingoboerner/dracor-textbook-mcp:<version>
```
