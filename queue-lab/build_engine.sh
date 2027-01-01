#!/usr/bin/env bash
# Build llama.cpp's server from one exact version. Takes about 5 minutes on 4 cores.
# Needs: git, cmake and a C++ compiler (sudo apt install git cmake g++)
set -euo pipefail
cd "$(dirname "$0")"

VERSION=v1.2.0
COMMIT=7b923e60af99239b876f33c192b736623ab573cf

if [ ! -d engine/source ]; then
    git clone --quiet --depth 1 --branch "$VERSION" https://github.com/ggml-org/llama.cpp engine/source
fi
# A tag can be moved to other code. A commit cannot.
if [ "$(git -C engine/source rev-parse HEAD)" != "$COMMIT" ]; then
    echo "engine/source is not llama.cpp $VERSION. Delete it and run this again." >&2
    exit 1
fi

cmake -S engine/source -B engine/build -DCMAKE_BUILD_TYPE=Release -DBUILD_SHARED_LIBS=OFF \
    -DLLAMA_BUILD_UI=OFF -DLLAMA_USE_PREBUILT_UI=OFF -DLLAMA_OPENSSL=OFF
cmake --build engine/build --target llama-server --parallel "${BUILD_JOBS:-$(nproc)}"
engine/build/bin/llama-server --version
