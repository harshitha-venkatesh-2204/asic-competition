# Direction 3: proof-carrying firmware (`tools/pcprove.py`)

Proposer: **scripted, rule-based** (no LLM/API used). From the assembled program it proposes pc_range, per-pin
never_driven, never_halts, no_violation / viol_* facts, no_fuzz, x/y/dly bounds, cert_state_space (coarse reachable-state
invariant) and deliberate guesses (oe_sticky, idle_at_top). Each property gets its own harness in `formal/pc/<prog>/<id>/`:
BMC depth 12, then k-induction k=4. PROVED / REFUTED (counterexample) / BOUNDED (BMC ok, induction fails). Accepted = PROVED.
Certificates: `formal/pc/<prog>/certificate.json`. `--mutants` mutates program words and re-checks accepted properties.

| program | accepted / proposed | mutants killed | not proved |
|---|---|---|---|
| uart_tx | 16/17 | 2/7 | no_fuzz=BOUNDED |
| uart_rx | 17/17 | 2/6 | - |
| spi_mode0 | 17/18 | 6/10 | no_fuzz=BOUNDED |
| i2c_master | 15/17 | 10/49 | no_fuzz=BOUNDED, pin7_oe_sticky=BOUNDED |
| chk_uart | 20/20 | 5/16 | - |
| chk_i2c | 21/21 | 3/21 | - |
| chk_spi_mode0 | 19/19 | 3/28 | - |

**Acceptance 125/129 = 97%. Mutant kill rate 31/137 = 23%.**

Honest notes
- Rejections are the BOUNDED `no_fuzz` cases (fz_p unconstrained in the induction step) and refuted guesses: the filter working.
- Kill rate is low: these are safety/shape invariants, not functional specs. Survivors are mostly `jmp+1` / `const+1` mutants
  that stay inside the same pc range, pin set and bounds. Killing them needs a functional reference (the P4-style spec
  generator), which was **not built**.
- The chk_spi_mode0 mutant pass was cut off by a session interruption (partial counts).
- Run against a clean pre-C1..F2 snapshot of pe_core (those commits add assertions only).
