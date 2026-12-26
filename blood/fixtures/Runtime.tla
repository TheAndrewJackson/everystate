---- MODULE Runtime ----
EXTENDS Naturals, TLC
VARIABLE x
Init == x = 0 /\ TLCSet(1, 0)
Next == x < 2 /\ x' = x + 1 /\ TLCSet(1, x + 1)
Once == Print("once", TRUE)
Inv == Once /\ PrintT(<<x, TLCGet(1), TLCGet("level")>>) /\ x = TLCGet(1)
====
