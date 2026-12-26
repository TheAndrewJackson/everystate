---- MODULE AssertStep ----
EXTENDS Naturals, TLC
VARIABLE x
Init == x = 0
Next == x' = (x + 1) % 3 /\ Assert(x < 1, "boom")
====
