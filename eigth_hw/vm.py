import json
import sys
from dataclasses import dataclass

from common import (
    InputReader, InterpreterError, SExpression, State, binop, elements,
    format_value, get_element, is_int, literal_value, match_pattern, set_element, truth,
)


@dataclass
class Function:
    label: str
    params: list


@dataclass
class CallFrame:
    return_pc: int
    scopes: list
    stack_base: int
    result: object = 0


class Interpreter(State):
    def __init__(self, program):
        super().__init__()
        if not isinstance(program, list):
            raise InterpreterError("Program must be a JSON array")
        self.program = program
        self.stack = []
        self.output = []
        self.declarations = None
        self.call_stack = []
        self.labels = {}
        self.pc = 0
        self.reader = InputReader()
        for index, instruction in enumerate(program):
            if isinstance(instruction, dict) and "LABEL" in instruction:
                label = instruction["LABEL"]
                if label in self.labels:
                    raise InterpreterError(f'Duplicate label: "{label}"')
                self.labels[label] = index

    def pop(self):
        if not self.stack:
            raise InterpreterError("Stack is empty")
        return self.stack.pop()

    def pop_args(self, count):
        if not is_int(count) or count < 0:
            raise InterpreterError("Invalid argument count")
        args = [self.pop() for _ in range(count)]
        return list(reversed(args))

    def jump(self, label):
        if label not in self.labels:
            raise InterpreterError(f'Unknown label: "{label}"')
        self.pc = self.labels[label]

    def enter(self, declarations):
        scope = dict.fromkeys(declarations["vars"], 0)
        self.scopes.append(scope)
        for name, entry in declarations["functions"].items():
            scope["fun", name] = Function(entry["label"], entry["params"])

    def call(self, instruction):
        name, argc = instruction["name"], instruction["argc"]
        function = self.load(("fun", name))
        if argc != len(function.params):
            raise InterpreterError(f"{name} expects {len(function.params)} arguments, got {argc}")
        arguments = self.pop_args(argc)
        self.call_stack.append(CallFrame(self.pc, self.scopes, len(self.stack)))
        self.scopes = [*self.scopes, dict(zip(function.params, arguments))]
        self.jump(function.label)

    def execute_simple(self, name):
        if name == "READ":
            self.stack.append(self.reader.read())
        elif name == "WRITE":
            self.output.append(self.pop())
        elif name == "DUP":
            value = self.pop()
            self.stack.extend([value, value])
        elif name in ("POP", "DROP"):
            self.pop()
        elif name == "LENGTH":
            self.stack.append(len(elements(self.pop())))
        elif name == "ELEM":
            index = self.pop()
            value = self.pop()
            self.stack.append(get_element(value, index))
        elif name == "SET":
            item = self.pop()
            index = self.pop()
            value = self.pop()
            set_element(value, index, item)
        elif name == "SCOPE":
            if self.declarations is not None:
                raise InterpreterError("Scope is already being declared")
            self.declarations = {}
        elif name == "ENTER":
            if self.declarations is None:
                raise InterpreterError("No scope to enter")
            self.scopes.append(self.declarations)
            self.declarations = None
        elif name == "LEAVE":
            if not self.scopes:
                raise InterpreterError("No scope to leave")
            self.scopes.pop()
        elif name == "SET_RESULT":
            if not self.call_stack:
                raise InterpreterError("Return outside a function")
            self.call_stack[-1].result = self.pop()
        elif name == "RET":
            if not self.call_stack:
                raise InterpreterError("Return outside a function")
            frame = self.call_stack.pop()
            del self.stack[frame.stack_base:]
            self.scopes = frame.scopes
            self.pc = frame.return_pc
            self.stack.append(frame.result)
        elif name == "MF":
            raise InterpreterError("No matching pattern")
        elif name == "FAIL":
            raise InterpreterError(f"No matching pattern for {format_value(self.pop())}")
        else:
            raise InterpreterError(f'Unknown instruction: "{name}"')

    def execute(self, instruction):
        self.pc += 1
        if isinstance(instruction, str):
            self.execute_simple(instruction)
            return
        if not isinstance(instruction, dict) or len(instruction) != 1:
            raise InterpreterError(f"Invalid instruction: {instruction!r}")
        operation, argument = next(iter(instruction.items()))
        if operation == "CONST":
            self.stack.append(literal_value(argument))
        elif operation == "STRING":
            self.stack.append(literal_value(argument))
        elif operation == "LD":
            if self.declarations is not None and argument in self.declarations:
                self.stack.append(self.declarations[argument])
            else:
                self.stack.append(self.load(argument))
        elif operation == "ST":
            value = self.pop()
            if self.declarations is not None:
                self.declarations[argument] = value
            else:
                self.store(argument, value)
        elif operation == "BINOP":
            right = self.pop()
            left = self.pop()
            self.stack.append(binop(argument, left, right))
        elif operation == "ARRAY":
            self.stack.append(self.pop_args(argument))
        elif operation == "SEXP":
            name, count = argument
            self.stack.append(SExpression(name, self.pop_args(count)))
        elif operation == "LABEL":
            pass
        elif operation == "JMP":
            self.jump(argument)
        elif operation == "JZ":
            if not truth(self.pop()):
                self.jump(argument)
        elif operation == "JNZ":
            if truth(self.pop()):
                self.jump(argument)
        elif operation == "ENTER":
            self.enter(argument)
        elif operation == "CALL":
            self.call(argument)
        elif operation == "PATT":
            value = self.pop()
            if isinstance(argument, dict) and "tag" in argument:
                tag = argument["tag"]
                matched = (
                    isinstance(value, SExpression)
                    and value.name == tag["name"]
                    and len(value.args) == tag["length"]
                )
            elif argument in ("int", "array", "string", "sexp"):
                matched = match_pattern(f"#{argument}", value, {})
            else:
                raise InterpreterError(f"Invalid PATT operand: {argument!r}")
            self.stack.append(int(matched))
        elif operation == "MATCH":
            bindings = {}
            if match_pattern(argument["pattern"], self.pop(), bindings):
                self.scopes.append(bindings)
            else:
                self.jump(argument["fail"])
        else:
            raise InterpreterError(f'Unknown instruction: "{operation}"')

    def run(self):
        while self.pc < len(self.program):
            self.execute(self.program[self.pc])
        return self.output


def main():
    if len(sys.argv) not in (2, 3) or sys.argv[2:] not in ([], ["--reference-output"]):
        print("Usage: python3 vm.py <program.json> [--reference-output]", file=sys.stderr)
        sys.exit(1)
    try:
        with open(sys.argv[1], encoding="utf-8") as file:
            program = json.load(file)
        output = Interpreter(program).run()
        if output:
            separator = ", " if len(sys.argv) == 3 else "\n"
            print(separator.join(format_value(value) for value in output))
    except (OSError, ValueError, KeyError, InterpreterError) as error:
        print(f"Interpreter error: {error}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
