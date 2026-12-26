---- MODULE Return ----
EXTENDS Integers
VARIABLE x
Init == x = 0
Next == x' = 1 - x
Monotone == [][x' > x]_x
====
