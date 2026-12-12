#!/bin/sh
# Start a throwaway Ollama model server (OpenAI-compatible API on :11434) for CI and local
# integration tests, and pull the two small open models the AI tests use. Nothing here is a
# production setting: see docs/operations/AI.md for real deployments.
#   OLLAMA_IMAGE        optional, defaults to the pinned server image
#   OLLAMA_CHAT_MODEL   optional, defaults to qwen2.5:0.5b (about 400 MB)
#   OLLAMA_EMBED_MODEL  optional, defaults to nomic-embed-text (about 270 MB)
set -eu
image=${OLLAMA_IMAGE:-ollama/ollama:0.13.5}
chat=${OLLAMA_CHAT_MODEL:-qwen2.5:0.5b}
embed=${OLLAMA_EMBED_MODEL:-nomic-embed-text}
docker run -d --name ollama -p 127.0.0.1:11434:11434 "$image" >/dev/null
for i in $(seq 1 60); do
  curl -sf http://127.0.0.1:11434/api/version >/dev/null && break
  [ "$i" = 60 ] && { docker logs ollama; exit 1; }
  sleep 1
done
docker exec ollama ollama pull "$chat"
docker exec ollama ollama pull "$embed"
# One short call loads the chat model, so the first test does not pay the load time.
curl -sf http://127.0.0.1:11434/v1/chat/completions -H 'Content-Type: application/json' \
  -d "{\"model\":\"$chat\",\"messages\":[{\"role\":\"user\",\"content\":\"hi\"}],\"max_tokens\":1}" \
  >/dev/null
echo "Ollama is ready with $chat and $embed"
