#!/bin/bash
set -eu

if [ "$#" -ne 1 ]; then
  echo "Usage: ./run.sh <ast.json>" >&2
  exit 1
fi

SCRIPT_DIR=$(cd -- "$(dirname -- "$0")" && pwd)
BUILD_DIR=$(mktemp -d)
trap 'rm -rf -- "$BUILD_DIR"' EXIT

python3 "$SCRIPT_DIR/compiler.py" "$1" "$BUILD_DIR/program.bc.json"
python3 "$SCRIPT_DIR/asm_compiler.py" "$BUILD_DIR/program.bc.json" "$BUILD_DIR/main.s"
clang -arch arm64 "$BUILD_DIR/main.s" -o "$BUILD_DIR/program"
"$BUILD_DIR/program"
