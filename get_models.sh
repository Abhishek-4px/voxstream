#!/usr/bin/env bash
# Fetch the open Kokoro-82M ONNX weights (Apache-2.0) from the kokoro-onnx release.
set -e
mkdir -p models && cd models
for f in kokoro-v1.0.onnx voices-v1.0.bin; do
  [ -f "$f" ] || curl -L -o "$f" "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/$f"
done
