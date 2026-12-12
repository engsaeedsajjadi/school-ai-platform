#!/bin/sh
# Start a throwaway whisper.cpp server for CI and local integration tests of speech to text
# (REM-007). It answers the OpenAI-compatible /v1/audio/transcriptions protocol the API's
# `openai` STT adapter speaks. Nothing here is a production setting: see docs/operations/AI.md.
#   WHISPER_VERSION     optional, defaults to the pinned whisper.cpp release
#   WHISPER_MODEL       optional, ggml model name, defaults to base.en (about 150 MB)
#   WHISPER_MODEL_PATH  optional, an already downloaded model file (skips the download)
#   WHISPER_PORT        optional, defaults to 8090
#   WHISPER_DIR         optional, build directory, defaults to /tmp/whisper.cpp
set -eu
version=${WHISPER_VERSION:-v1.9.6}
model=${WHISPER_MODEL:-base.en}
port=${WHISPER_PORT:-8090}
dir=${WHISPER_DIR:-/tmp/whisper.cpp}
if [ ! -x "$dir/build/bin/whisper-server" ]; then
  rm -rf "$dir"
  git clone -q --depth 1 -b "$version" https://github.com/ggml-org/whisper.cpp.git "$dir"
  cmake -S "$dir" -B "$dir/build" -DCMAKE_BUILD_TYPE=Release -DWHISPER_BUILD_TESTS=OFF >/dev/null
  cmake --build "$dir/build" -j "$(nproc)" --target whisper-server >/dev/null
fi
path=${WHISPER_MODEL_PATH:-}
if [ -z "$path" ]; then
  sh "$dir/models/download-ggml-model.sh" "$model" "$dir/models" >/dev/null
  path="$dir/models/ggml-$model.bin"
fi
nohup "$dir/build/bin/whisper-server" -m "$path" --host 127.0.0.1 --port "$port" \
  --inference-path /v1/audio/transcriptions >/tmp/whisper.log 2>&1 &
for i in $(seq 1 60); do
  curl -s -o /dev/null "http://127.0.0.1:$port/" && break
  [ "$i" = 60 ] && { cat /tmp/whisper.log; exit 1; }
  sleep 1
done
echo "whisper.cpp $version is ready on :$port with $(basename "$path")"
