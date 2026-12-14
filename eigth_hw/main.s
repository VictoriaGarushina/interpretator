.text
.globl _main
.p2align 2
_main:
    stp x29, x30, [sp, #-16]!
    mov x29, sp
    sub sp, sp, #16
    movz x0, #0
    str x0, [sp, #-16]!
    ldr x0, [sp], #16
    str x0, [x29, #-8]
    movz x0, #0
    str x0, [sp, #-16]!
    ldr x0, [sp], #16
    str x0, [x29, #-16]
    bl Lread_int
    str x0, [sp, #-16]!
    ldr x0, [sp], #16
    str x0, [x29, #-8]
    bl Lread_int
    str x0, [sp, #-16]!
    ldr x0, [sp], #16
    str x0, [x29, #-16]
    ldr x0, [x29, #-8]
    str x0, [sp, #-16]!
    ldr x0, [x29, #-16]
    str x0, [sp, #-16]!
    ldr x1, [sp], #16
    ldr x0, [sp], #16
    add x0, x0, x1
    str x0, [sp, #-16]!
    ldr x0, [sp], #16
    bl Lprint_int
    mov w0, #0
Lmain_return:
    mov sp, x29
    ldp x29, x30, [sp], #16
    ret

Lprint_int:
    stp x29, x30, [sp, #-16]!
    mov x29, sp
    str x0, [sp, #-16]!
    adrp x0, Lprint_format@PAGE
    add x0, x0, Lprint_format@PAGEOFF
    bl _printf
    mov sp, x29
    ldp x29, x30, [sp], #16
    ret

Lread_int:
    stp x29, x30, [sp, #-16]!
    mov x29, sp
    sub sp, sp, #16
    add x9, sp, #8
    str x9, [sp]
    adrp x0, Lread_format@PAGE
    add x0, x0, Lread_format@PAGEOFF
    bl _scanf
    cmp w0, #1
    b.ne Lread_error
    ldr x0, [sp, #8]
    mov sp, x29
    ldp x29, x30, [sp], #16
    ret
Lread_error:
    mov w0, #1
    bl _exit
    brk #0

.section __TEXT,__cstring,cstring_literals
Lprint_format: .asciz "%ld\n"
Lread_format: .asciz "%ld"
