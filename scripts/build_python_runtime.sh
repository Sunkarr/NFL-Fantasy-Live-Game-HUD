#!/bin/bash
# Puts a relocatable Python with the packages from requirements.txt into the directory given as argument.
# The result needs no Python on the target Mac and runs on macOS 11 or newer (Apple Silicon).
# It is cached in build/, delete that folder to get newer package versions.
set -euo pipefail
cd "$(dirname "$0")/.."

TARGET="${1:?usage: scripts/build_python_runtime.sh <target directory>}"

# https://github.com/astral-sh/python-build-standalone/releases (checksum: SHA256SUMS of the release)
PYTHON_VERSION="3.12.14"
PYTHON_RELEASE="20260924"
PYTHON_SHA256="c2edb321cd32ec2b170df208db0446dccc4398db602ca27cf2079098fb1f7d9d"
ARCHIVE="cpython-${PYTHON_VERSION}+${PYTHON_RELEASE}-aarch64-apple-darwin-install_only_stripped.tar.gz"
URL="https://github.com/astral-sh/python-build-standalone/releases/download/${PYTHON_RELEASE}/${ARCHIVE/+/%2B}"

KEY="$(cat requirements.txt "$0" | shasum -a 256 | cut -c1-12)"
CACHED="build/python-runtime-${KEY}"

if [ ! -d "$CACHED" ]; then
    mkdir -p build
    if ! echo "${PYTHON_SHA256}  build/${ARCHIVE}" | shasum -a 256 -c - > /dev/null 2>&1; then
        echo "⬇️  Downloading Python ${PYTHON_VERSION}..."
        curl -fsSL --retry 3 -o "build/${ARCHIVE}" "$URL"
        echo "${PYTHON_SHA256}  build/${ARCHIVE}" | shasum -a 256 -c -
    fi

    WORK="$(mktemp -d build/python-runtime.XXXXXX)"
    trap 'rm -rf "$WORK"' EXIT
    tar -xzf "build/${ARCHIVE}" -C "$WORK"
    PY="$WORK/python/bin/python3"
    LIB="$WORK/python/lib/python3.12"

    # Wheels for macOS 11, so that the packages don't need the (newer) macOS of the build machine
    echo "📦 Installing the packages from requirements.txt..."
    "$PY" -E -s -m pip install -q --disable-pip-version-check --no-compile \
        --only-binary=:all: --platform macosx_11_0_arm64 --target "$LIB/site-packages" --upgrade \
        -r requirements.txt

    # Parts of the standard library that the backend doesn't use
    rm -rf "$WORK"/python/{include,share} "$WORK"/python/lib/{pkgconfig,tcl*,tk*,itcl*,thread*,libtcl*,libtk*} \
        "$LIB"/{test,idlelib,tkinter,turtledemo,ensurepip,lib2to3} "$LIB"/lib-dynload/_tkinter* \
        "$LIB"/site-packages/{bin,pip,pip-*}
    find "$WORK/python/bin" -mindepth 1 ! -name 'python3' ! -name 'python3.12' -delete

    # The bundle is signed and must not change, so the bytecode is compiled now.
    # unchecked-hash: stays valid although copying changes the file times
    "$PY" -E -s -m compileall -q --invalidation-mode unchecked-hash -s "$WORK/python" "$LIB"

    "$PY" -E -s -B -c "import fastapi, uvicorn, uvloop, httptools, websockets, httpx, dotenv, pydantic, requests, ssl, sqlite3"
    mv "$WORK/python" "$CACHED"
fi

rm -rf "$TARGET"
cp -Rp "$CACHED" "$TARGET"
