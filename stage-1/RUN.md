# Run

```sh
docker build -t exposure-stage1 .
docker run --rm -p 8080:8080 -e PORT=8080 exposure-stage1
curl http://localhost:8080/health
```

State persists in `/app/data/state.json` inside the container filesystem (survives container restart/kill, synced with fsync before responses). No outbound network needed at runtime; stdlib only.
