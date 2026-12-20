import json
import sys


class AssemblyError(Exception):
    pass


ARITHMETIC = {
    "+": ("add x0, x0, x1",),
    "-": ("sub x0, x0, x1",),
    "*": ("mul x0, x0, x1",),
    "/": ("sdiv x0, x0, x1",),
    "%": ("sdiv x2, x0, x1", "msub x0, x2, x1, x0"),
}
CONDITIONS = {"==": "eq", "!=": "ne", "<": "lt", "<=": "le", ">": "gt", ">=": "ge"}
LOGICAL = {"&&": "and", "!!": "orr"}


def load_integer(register, value):
    if type(value) is not int or not -(1 << 63) <= value < (1 << 63):
        raise AssemblyError(f"Expected a signed 64-bit integer, got {value!r}")
    bits = value & ((1 << 64) - 1)
    instructions = [f"movz {register}, #{bits & 0xFFFF}"]
    for shift in (16, 32, 48):
        part = (bits >> shift) & 0xFFFF
        if part:
            instructions.append(f"movk {register}, #{part}, lsl #{shift}")
    return instructions


def lower_binop(operator):
    if operator in ARITHMETIC:
        return ARITHMETIC[operator]
    if operator in CONDITIONS:
        return ("cmp x0, x1", f"cset x0, {CONDITIONS[operator]}")
    if operator in LOGICAL:
        return (
            "cmp x0, #0",
            "cset x0, ne",
            "cmp x1, #0",
            "cset x1, ne",
            f"{LOGICAL[operator]} x0, x0, x1",
        )
    raise AssemblyError(f"Unsupported ARM64 binary operator: {operator!r}")


def generate_asm(bytecode):
    if not isinstance(bytecode, list):
        raise AssemblyError("Bytecode must be a JSON array")
    instructions = []
    scopes = [{}]
    slot_count = 0
    labels = {}

    def allocate_slot():
        nonlocal slot_count
        slot_count += 1
        return -8 * slot_count

    for inst in bytecode:
        if isinstance(inst, str):
            op, value = inst, None
        elif isinstance(inst, dict) and len(inst) == 1:
            (op, value), = inst.items()
        else:
            raise AssemblyError(f"Invalid instruction: {inst!r}")
        if op in ("LD", "ST", "LABEL", "JMP", "JZ", "JNZ", "BINOP"):
            if not isinstance(value, str) or not value:
                raise AssemblyError(f"{op} requires a nonempty string operand")
        if op == "ENTER":
            if value and value["functions"]:
                raise AssemblyError("ARM64 supports only the main function")
            scope = {name: allocate_slot() for name in value["vars"]} if value else {}
            scopes.append(scope)
            value = list(scope.values())
        elif op == "LEAVE":
            if len(scopes) == 1:
                raise AssemblyError("LEAVE without ENTER")
            scopes.pop()
        elif op in ("LD", "ST"):
            for scope in reversed(scopes):
                if value in scope:
                    value = scope[value]
                    break
            else:
                offset = allocate_slot()
                scopes[0][value] = offset
                value = offset
        if op == "LABEL":
            if value in labels:
                raise AssemblyError(f"Duplicate bytecode label: {value!r}")
            labels[value] = f"Lbytecode_{len(labels)}"
        instructions.append((op, value))

    frame_size = (8 * slot_count + 15) // 16 * 16
    asm = [".text", ".globl _main", ".p2align 2", "_main:"]

    def emit(*lines):
        asm.extend(f"    {line}" for line in lines)

    def push():
        emit("str x0, [sp, #-16]!")

    def pop(register="x0"):
        emit(f"ldr {register}, [sp], #16")

    def access_local(operation, offset):
        if offset >= -256:
            emit(f"{operation} x0, [x29, #{offset}]")
        else:
            emit(*load_integer("x9", offset))
            emit(f"{operation} x0, [x29, x9]")

    emit("stp x29, x30, [sp, #-16]!", "mov x29, sp")
    if frame_size > 4095:
        emit(*load_integer("x9", frame_size), "sub sp, sp, x9")
    elif frame_size:
        emit(f"sub sp, sp, #{frame_size}")

    for op, value in instructions:
        if op == "ENTER":
            if value:
                emit("mov x0, #0")
                for offset in value:
                    access_local("str", offset)
            continue
        if op == "LEAVE":
            continue
        if op == "CONST":
            emit(*load_integer("x0", value))
            push()
        elif op == "LD":
            access_local("ldr", value)
            push()
        elif op == "ST":
            pop()
            access_local("str", value)
        elif op == "BINOP":
            pop("x1")
            pop()
            if value in ("/", "%"):
                emit("cbz x1, Lruntime_error")
            emit(*lower_binop(value))
            push()
        elif op == "READ":
            emit("bl Lread_int")
            push()
        elif op == "WRITE":
            pop()
            emit("bl Lprint_int")
        elif op == "DUP":
            emit("ldr x0, [sp]")
            push()
        elif op == "POP":
            emit("add sp, sp, #16")
        elif op == "LABEL":
            asm.append(f"{labels[value]}:")
        elif op in ("JMP", "JZ", "JNZ"):
            if value not in labels:
                raise AssemblyError(f"Unknown bytecode label: {value!r}")
            if op == "JMP":
                emit(f"b {labels[value]}")
            else:
                pop()
                branch = "cbz" if op == "JZ" else "cbnz"
                emit(f"{branch} x0, {labels[value]}")
        elif op == "RET":
            pop()
            emit("b Lmain_return")
        else:
            raise AssemblyError(f"Unsupported ARM64 bytecode instruction: {op}")

    emit("mov w0, #0")
    asm.append("Lmain_return:")
    emit("mov sp, x29", "ldp x29, x30, [sp], #16", "ret")

    asm.extend(("", "Lprint_int:"))
    emit(
        "stp x29, x30, [sp, #-16]!",
        "mov x29, sp",
        "str x0, [sp, #-16]!",
        "adrp x0, Lprint_format@PAGE",
        "add x0, x0, Lprint_format@PAGEOFF",
        "bl _printf",
        "mov sp, x29",
        "ldp x29, x30, [sp], #16",
        "ret",
    )
    asm.extend(("", "Lread_int:"))
    emit(
        "stp x29, x30, [sp, #-16]!",
        "mov x29, sp",
        "sub sp, sp, #16",
        "add x9, sp, #8",
        "str x9, [sp]",
        "adrp x0, Lread_format@PAGE",
        "add x0, x0, Lread_format@PAGEOFF",
        "bl _scanf",
        "cmp w0, #1",
        "b.ne Lruntime_error",
        "ldr x0, [sp, #8]",
        "mov sp, x29",
        "ldp x29, x30, [sp], #16",
        "ret",
    )
    asm.append("Lruntime_error:")
    emit("mov w0, #1", "bl _exit", "brk #0")
    asm.extend((
        "",
        ".section __TEXT,__cstring,cstring_literals",
        'Lprint_format: .asciz "%ld\\n"',
        'Lread_format: .asciz "%ld"',
    ))
    return "\n".join(asm) + "\n"


def main():
    if len(sys.argv) != 3:
        print("Usage: python3 asm_compiler.py <bytecode.json> <main.s>", file=sys.stderr)
        return 1
    try:
        with open(sys.argv[1], encoding="utf-8") as file:
            assembly = generate_asm(json.load(file))
        with open(sys.argv[2], "w", encoding="utf-8") as file:
            file.write(assembly)
    except (OSError, ValueError, KeyError, AssemblyError) as error:
        print(f"ARM64 compilation error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
