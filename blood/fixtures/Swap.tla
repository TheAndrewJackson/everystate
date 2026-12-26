---- MODULE Swap ----
EXTENDS Naturals
VARIABLES x, y
A == INSTANCE Pair WITH x <- y, y <- x, Limit <- 2
B == INSTANCE Pair WITH Limit <- 1
Init == x = 0 /\ y = 0
Next == A!Step \/ B!Step
Safe == x <= 1 /\ y <= 2
====
