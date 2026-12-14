#!/bin/bash
set -e

if [ -z "$1" ]; then
  echo "Usage: ./run.sh <ast.json>"
  exit 1
fi

AST_FILE=$1
BC_FILE="out.json"
ASM_FILE="main.s"
EXEC_FILE="my_prog"

echo "1. Компиляция AST в байт-код..."
python3 compiler.py "$AST_FILE" "$BC_FILE"

echo "2. Генерация ARM64 ассемблера..."
python3 asm_compiler.py "$BC_FILE" "$ASM_FILE"

echo "3. Сборка Clang..."
clang -arch arm64 "$ASM_FILE" -o "$EXEC_FILE"

echo "4. Запуск:"
./"$EXEC_FILE"