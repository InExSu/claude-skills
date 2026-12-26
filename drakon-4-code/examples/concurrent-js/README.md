# Concurrent native DRAKON → JavaScript

The input is the same native DRAKON bundle and typed computational model
validated by DrakonHub's ConcurrentGroup (v1). Generate the module:

```sh
python3 drakon-4-code/scripts/compile_concurrent_js.py drakonhub/examples/concurrent-order/group.json /tmp/generated.mjs
python3 drakon-4-code/scripts/compile_concurrent_js.py drakonhub/examples/concurrent-order/group.json /tmp/generated.mjs --check
python3 drakon-4-code/examples/concurrent-js/verify.py
```

The generated standalone ES module exports initial(input), transition(state,
input, actor), successors(state,input), terminal(state), propertyFailure(state,
input), replay(input,trace). Transition returns null for a disabled actor or
[target, nodeRecords]. The caller selects the enabled actor: no implicit
scheduler, IO, threads or real-time guarantees are introduced. Each handler
has static mode and node dispatch generated from the validated native graph,
not an embedded graph interpreter. Computation uses the existing checked
expression compiler and shared ES runtime. The caller must supply trusted
states obtained from initial/transition, not arbitrary external snapshots.

The verifier independently traverses the Python model and compares the JS
initial configurations, each actor's transition (including disabled transitions
and node trace), properties, terminal predicate, and mutation counterexamples.
The base oracle is 8 finite inputs, 169 configurations, 208 enabled edges.
Mutations include premature shipping, compensation failure, deadlock and
cycle; generated file drift must be rejected.

Scope: finite v1 groups, atomic handlers, 2–8 workers, no nested calls in
the group. JSON values obey JavaScript safe-integer and runtime size bounds.
Parity is evidence for the explored input domain and mutation cases, not a
proof for arbitrary environments. The model checker stays in Python;
generated JavaScript executes the selected transition.
