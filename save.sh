#!/bin/sh
# Copies the repository (as a git bundle) and the model files to a folder that outlives this machine.
set -e; D="${1:?folder}/"; mkdir -p "$D"
git bundle create /tmp/vibe-check.bundle --all 2>/dev/null && cp /tmp/vibe-check.bundle "$D"
[ -f models/reviews/model.onnx ] && mkdir -p "$D/models/reviews" && cp models/reviews/* "$D/models/reviews/"; ls -la "$D"
mkdir -p "$D/models/asr" && cp models/asr/* "$D/models/asr/"
