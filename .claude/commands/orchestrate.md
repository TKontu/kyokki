# Orchestrate

Run the full loop: plan from canonical sources, dispatch bounded executors, review, merge,
reconcile, hand off.

1. Follow `CLAUDE.md`, `SPEC.md` and `.agent/config.toml`. Each step's procedure is in
   `.agent/commands/`.

2. The loop, one step at a time — each has its own command, and each stops for the operator:

   ```
   /takeoff       orient; bootstrap anything missing
   /status        (optional) tally and feasibility check
   /plan-round n  select parallel-safe items, write specs, write packets
                  → operator gives each packet to a fresh executor (/execute-task)
   /review-round  review every PR; fix small things, route large ones back
   /merge-round   merge the ready PRs, one at a time
   /reconcile     record results, re-point the frontier, write HANDOFF.md
   ```

3. Between steps, report state and stop. The operator dispatches executors, rules on decisions, and
   confirms merges — not you.

4. Never edit the target to make a returned PR fit. A divergence gets recorded (backlog outcome,
   deviation log, or a decision row), and a decision that changes the plan is the operator's.

The reconcile step is the one easiest to skip and the most expensive to have skipped — a round that
is merged but not reconciled leaves the next session pointed at stale work.
