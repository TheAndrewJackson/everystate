---- MODULE Bounds ----
EXTENDS Naturals, TLC
VARIABLE x
Init == x = 0
Next == x' = x + 1
Limit == x < 102
Count == TLCGet("stats").traces < 1002
====
