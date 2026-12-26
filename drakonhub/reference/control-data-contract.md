# Control/data separation (proposed interpreter contract)

Apply the automata-based design principle: control state identifies the current mode of behavior; computational state stores domain values. Do not encode a mode implicitly as a combination of flags or counters when it changes the set of legal transitions.

## Design procedure for agents

1. Extract events, control modes, data variables, guards, actions, and observable outcomes from prose. Record ambiguities explicitly.
2. Define initial and terminal control modes and a typed data schema separately.
3. For each transition specify source mode, event, pure guard over a snapshot, action, target mode. Reject ambiguous enabled transitions unless explicit nondeterminism is intended.
4. Keep control mode writes exclusive to the transition engine. Actions update declared data only. Guards have no side effects.
5. Represent concurrent automata by a vector of local modes, not a manually flattened Cartesian product. Declare shared data, ownership, atomic action boundaries and synchronization explicitly.
6. Generate tests from the model, including negative cases and intentionally mutated guards/actions. Preserve the original prose and traceability to requirements.

## Interpreter acceptance criteria

- Configuration identity includes control vector, data, pending events and all execution-relevant synchronization state; never deduplicate solely by control mode.
- A transition evaluates its guard and commits its declared data changes and target mode atomically in the abstract model. Failed actions must not partially commit.
- Report terminal success, terminal failure, deadlock, and bounded/incomplete exploration separately. A bound is not proof of termination.
- Explore all enabled interleavings under the declared atomicity model. Replay must identify the automaton and transition and reject disabled steps.
- Check invariants initially and after each committed transition. Report counterexample traces with control and data snapshots.
- Preserve existing DSL semantics until a versioned extension and regression tests are available.

## Example: order fulfillment

Control modes: order = NEW, ACTIVE, SHIPPED, CANCELLED; payment = PENDING, PAID, FAILED; stock = PENDING, RESERVED, REJECTED.
Data: quantity, available, attempts, payment_reference.
Payment and stock can proceed independently. Shipping is enabled only when payment is PAID and stock is RESERVED. A rejection triggers cancellation and any required compensation; cancellation is not complete until compensation completes (model a separate CANCELLING mode).
Invariants: available >= 0; SHIPPED implies PAID and RESERVED; cancellation never leaves an uncompensated reservation or charge at terminal completion.
Test both completion orders, failure during either branch, retries at their bounds, duplicate events, and premature shipping. A mutated shipping guard must yield a replayable counterexample.

## Implementation sequence

This document is a proposal, not a claim of implemented behavior. Next: inspect existing interpreter and state format, add a backward-compatible executable transition model, integrate run/explore/check/replay, then add nested automata and deadlock diagnostics. Update SKILL.md only with verified capabilities and clearly marked design guidance.
