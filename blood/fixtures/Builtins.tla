---- MODULE Builtins ----
EXTENDS Reals, Randomization, TLCExt, TLC, FiniteSets
Plus(a,b) == a+b
ASSUME PrintT(<<3 \in Real, "str" \in Any, 6/3, IsFiniteSet(Any)>>)
ASSUME PrintT(<<TLCGetAndSet(3, Plus, 4, 8), TLCGet(3), TLCGetAndSet(3, Plus, 1, 5), TLCGet(3)>>)
ASSUME PrintT(RandomSubset(2, 1..4))
ASSUME PrintT(RandomSetOfSubsets(3, 2, 1..5))
ASSUME PrintT(RandomSubsetSet(3, "0.75", 1..3))
ASSUME PrintT(RandomSubset(4, 1..200))
VARIABLE x
I == x = 0
N == x' = x
====
