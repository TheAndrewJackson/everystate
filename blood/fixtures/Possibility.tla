---- MODULE Possibility ----
EXTENDS Naturals, TLC, TLCExt
VARIABLE x
I == x = 0
N == x' = 1 \/ x' = 0
Here == x = 1
Step == x' > x
Miss == x = 2
TraceCounts == PrintT(TLCGet("s:_possible"))
====
