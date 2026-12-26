---- MODULE Pair ----
EXTENDS Naturals
CONSTANT Limit
VARIABLES x, y
Step == x < Limit /\ x' = x + 1 /\ UNCHANGED y
====
