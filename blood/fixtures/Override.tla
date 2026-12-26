---- MODULE Override ----
EXTENDS Naturals, Issue268Lib
VARIABLE x
I == INSTANCE Issue268Lib WITH K <- x
Init == x = 0
Next == x' = (x + 1) % 3
Safe == I!F # 2
Direct == I!Op = x
====
