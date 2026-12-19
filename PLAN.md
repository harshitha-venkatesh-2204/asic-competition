# Dec 13 competitive push (ranked gap list)

Harshitha, 2026-12-13: "do everything to make us as competitive as possible." Scored as a strict judge would, against the contest FAQ (flexibility first, then protocols shown, unique architecture, design and verification, write-up weighted heavily, "favor designs that make the most of the area") and her three traits (complete working design, docs a judge can follow, one clear idea told well).

| rank | gap | why it costs points | fix | status |
|---|---|---|---|---|
| 1 | Area: 20.5 % of the 8x4 tiles used | FAQ: "we'll favor designs that make the most of the area"; every winner takes a full 8x4 slot | RTL only (second engine for concurrency, bigger program memory, CRC unit). Changes the "frozen Nov 2" story | **her decision**, prototype not started (see below) |
| 2 | One engine, no concurrent protocols | FAQ: "running protocols concurrently ... is a plus" | same RTL change as rank 1 | her decision |
| 3 | 10 Mbit Ethernet stretch goal untouched | named stretch goal | `firmware/eth_link.pe`: 10BASE-T link pulses + auto-negotiation bursts; `docs/ETHERNET.md` says why a frame can't fit | done 2026-12-13 (RTL sim 2/2, negative control); proof + mutation still to do |
| 4 | Demo board clock is 60 MHz, the design says 48 MHz | FAQ: board measured at 60 MHz. USB needs exactly 48 MHz; firmware dividers are all quoted for 48 MHz | document clock options and a 60 MHz divider table; ideally run the protocol suite at 60 MHz | doc done 2026-12-13 (docs/CLOCK.md); 60 MHz simulation still open |
| 5 | Judge's first 60 seconds | README top is good (one sentence, one picture) but the protocol table's CAN cell is a paragraph, and Ethernet isn't mentioned | trim the table, add the Ethernet row, link one command | partly done 2026-12-13 |
| 6 | No one-command reproduce | judges said they like being able to run tests themselves | `tools/reproduce.sh` | done 2026-12-13 |
| 7 | top_module still tt_um_hvenkatesh_protoemu | TT naming wants the GitHub user | renamed to `tt_um_harshitha_venkatesh_2204_protoemu` on branch push/dec13-rename; re-harden in /workspace/hardening/proj_rename, then precheck and post-PnR GL | harden running 2026-12-13; **do not merge until precheck and GL pass** |
| 8 | Low-speed USB is hardware, not firmware | FAQ: the more line coding the chip does itself the better: hardware does all of it, which is fine; firmware LS USB receive (NRZI + unstuffing) doesn't fit 8 opcodes | explain in the write-up | open (doc) |
| 9 | Writing that reads as machine-made | long parenthetical cells, repeated dates and counts | plain pass over README and submission pack | done 2026-12-18 |
| 10 | PS/2 per-bit inhibit | narrow edge case, proved and documented; 59 of 64 words used | leave as a documented limit | deferred, low value |
| 11 | No GitHub Action GDS run | rules ask for a passing GDS from the TT flow; FAQ allows the custom GDS action with a local flow | her call at submission (public repo, Actions) | her decision |

### RTL options for the unused area (her decision; nothing prototyped yet, numbers are estimates)

From `synth/stat.txt` (Yosys, IHP sg13g2, whole design flattened): 10,895 cells, 163,559 µm² of cell area, 51 % of it flip-flops (1,710 flops). The 64 x 16 program memory alone is 1,024 of those flops, about 50,000 µm² by the flop cell area. The 8x4 core area is 1,208,170 µm² and the routed design uses 20.5 % of it (with hold buffers and clock tree).

| option | rough added cell area | what a judge gets | cost |
|---|---|---|---|
| second engine with its own 64-word program | about 70,000 to 80,000 µm² (one core + memory + FIFOs, scaled from the totals above) | two protocols at once (FAQ: "a plus"), e.g. CAN + UART bridge | breaks "silicon frozen since Nov 2"; new host commands; full re-verify and re-harden (about 1 h harden + 45 min precheck + GL on this box) |
| 128 or 256-word program memory (flops, or an IHP SRAM macro) | about 50,000 µm² per extra 64 words in flops; SRAM smaller but needs the macro flow | room for PS/2 per-bit inhibit and bigger programs | same story cost; SRAM adds power-stripe and precheck risk (FAQ section on macros) |
| CRC-15 unit for CAN | small (a 15-bit LFSR plus control) | CAN node that can ACK and send error frames | ISA change; story cost |

Utilization would still be well under 50 % with any one of these. My recommendation: if she wants to spend the story, a second engine buys the most (concurrency is named in the FAQ, and "make the most of the area"); otherwise keep the frozen-silicon story, which is the entry's one clear idea.

### Running at the end of the Dec 13 session (pick these up)
- Re-harden of the renamed top module: /workspace/hardening/proj_rename, log /workspace/hardening/harden_8x4_rename.log, then precheck (precheck_rename.log) chained after it, then post-PnR GL (/workspace/hardening/gl_8x4_rename.log, run from /workspace/gl_rename) by gl_after_rename_1213.sh. /nix had been lost in a box replacement and was reinstalled on 2026-12-13 (same LibreLane store path as before). When all three pass, record the numbers in docs/LOCAL_HARDENING.md and the README sign-off table on PR #57, copy the new pnl netlist into test/gate_level_netlist.v, and merge.
- On the renamed RTL (PR #57 branch): engine 23/23, protocol suite 23/23 (21 old + 2 Ethernet), logs/test_engine_rtl_1213.log and logs/test_protocols_rtl_1213.log.
- eth_link.pe mutation run: /workspace/asic-eth, log logs/fw_mutants_eth_link_1213.log, report docs/fw_mutants_eth_link.md (JOBS=3, test_eth only). Record the score and triage survivors.
- eth_link.pe gate-level run on the synthesized netlist: /workspace/asic-eth/logs/test_eth_gl_1213.log.
- Still to do for Ethernet: a formal proof (like fw_ws2812.sby) and a 60 MHz simulation.

### Second engine (Harshitha approved 2026-12-13: "Do whichever will make us win")
- Branch rtl/dec13-dual-engine, draft [PR #62](https://github.com/harshitha-venkatesh-2204/asic-competition/pull/62). It contains the rename (PR #57) too. Design and evidence: docs/DUAL_ENGINE.md on that branch.
- RTL simulation on the dual-engine RTL: engine 23/23, protocols 21/21, USB 9/9, monitor 14/14, demo 1/1, new test_dual 2/2; 2 negative controls fail as they should; wdt.sby kind + bmc pass. Synth cell area 307,320 um2 vs 176,825 (one engine).
- Running: /workspace/hardening/chain_dual_1213.sh = harden of /workspace/hardening/proj_dual (harden_8x4_dual.log), then precheck (precheck_dual.log), then post-PnR GL of all suites from /workspace/gl_dual (gl_8x4_dual.log) and test_dual at GL (gl_8x4_dual_test_dual.out).
- Merge order: #57 first (when proj_rename harden + precheck + GL pass), then #62 only if every dual check passes: EXIT 0, DRC 0, LVS clean, antenna 0, setup and hold slack positive, precheck passed, every GL suite passing. Then record the dual metrics in docs/LOCAL_HARDENING.md and README, and replace test/gate_level_netlist.v with the dual pnl netlist. If anything fails, leave #62 as a draft with the failing log; the one-engine layout stays the fallback.
- Both prechecks use /workspace/hardening/tt_main, and its reports folder is shared; trust each precheck_*.log, not tt_main/precheck/reports, if the two overlap.

### Where things stand, 2026-12-13 about 16:00 CST (for the nightly run)
- **PR #57 (rename):** harden EXIT 0 at 15:39 (harden_8x4_rename.log): DRC 0, LVS clean, antenna 0, setup +6.41 ns, hold +0.260 ns, slew/cap 0/0, 20.5 %. Recorded in docs/LOCAL_HARDENING.md on the branch (logs/rename_8x4_metrics.json). Still running: precheck (/workspace/hardening/precheck_rename.log), then post-PnR GL from /workspace/gl_rename (gl_8x4_rename.log, ends with "GL DONE"). When precheck says "Precheck passed" and every GL suite passes: add those rows to LOCAL_HARDENING.md, copy /workspace/hardening/proj_rename/runs/wokwi/final/pnl/tt_um_harshitha_venkatesh_2204_protoemu.pnl.v to test/gate_level_netlist.v, update the README sign-off table, merge #57 (normal merge).
- **PR #62 (two engines):** the first layout (proj_dual) had 18 max-slew / 4 max-cap violations; that run was stopped. src/config.json on the branch now adds DESIGN_REPAIR_MAX_WIRE_LENGTH 500, GRT_DESIGN_REPAIR_MAX_WIRE_LENGTH 500, slew repair margins 30/30, GRT cap margin 30, RUN_POST_GRT_DESIGN_REPAIR 1. Re-harden in /workspace/hardening/proj_dual2 (harden_8x4_dual2.log). Post-route timing (56-openroad-stapostpnr): setup +8.36 ns, hold +0.250 ns, 0 setup/hold violations, **0 slew, 0 cap**, routing DRC 0, antenna 0, utilization 35.7 %, 22,926 std cells. Still to come from the same chain (chain_dual2_1213.sh): Magic DRC, LVS, final metrics, then precheck (waits for the rename chain because tt_main/precheck/reports is shared; precheck_dual2.log), then GL (waits for the rename GL; gl_8x4_dual2.log and gl_8x4_dual2_test_dual.out). Merge #62 after #57 only if all pass; then put the final numbers in LOCAL_HARDENING.md, README, DUAL_ENGINE.md and the submission pack, and replace test/gate_level_netlist.v with the dual pnl netlist.
- **Ethernet mutation run** still going (/workspace/asic-eth/logs/fw_mutants_eth_link_1213.log; report docs/fw_mutants_eth_link.md when done). The run started before PR #65, so the oe survivors it reports are already killed by the new test; re-run survivors with the current test before recording a score.

### Where things stand, 2026-12-19 (entry frozen)
- **Frozen by Harshitha on 2026-12-19:** "Let's not make any further changes and just do the final stuff. And publish it when the form opens." No further hardware, firmware or test changes are planned. The only remaining work is final bookkeeping so the repo is accurate and ready to publish when Jane Street opens the submission form. Publishing and submitting stay Harshitha's call; the repo stays private and nothing is submitted.
- **Gate-level result recorded.** The post-PnR run of test_can_node and test_ps2_perbit started 2026-12-18 21:21 CST and ended "GL CAN_PS2 DONE Fri Dec 18 23:54:04 CST 2026". test_can_node 4/4 (rc=0), test_ps2_perbit 3/3 (rc=0), 0 fail, 0 skip. It ran from /workspace/asic-imem/test with GATES=yes POWER_PINS=yes; that checkout's test/gate_level_netlist.v has the same SHA-256 as the committed proj_imem2 netlist test/gate_level_netlist.v (a45f8827...ee1c2), and its test files and the two firmware files match origin/master. Logs committed: logs/gl_8x4_imem2_can_ps2_summary.log, logs/gl_8x4_imem2_test_can_node_1218.log, logs/gl_8x4_imem2_test_ps2_perbit_1218.log.
- Docs updated to say so: README, docs/JANE_STREET_SUBMISSION.md, docs/LOCAL_HARDENING.md, docs/IMEM_CRC.md, docs/PROTOCOLS.md. Unchanged limits: no formal proof for can_node.pe or ps2_device_pb.pe, negative controls run on the RTL only, no silicon or FPGA run, CAN node base frames DLC 0..8.
- Dropped because of the freeze (not done): PS/2 per-bit mutation run for ps2_device_pb.pe; can_node.pe + can_rx.pe together on the two engines; triage of the 146 CAN node mutation survivors; 60 MHz protocol simulation; note on why USB is in hardware.

### Where things stand, 2026-12-18 night (nightly run)
- **Docs only.** Plain-language judge-facing pass over README.md and docs/JANE_STREET_SUBMISSION.md (Rank 9), plus removal of the stale Discord reminder from docs/JANE_STREET_SUBMISSION.md. Harshitha confirmed on 2026-12-16 that she has no Discord account; discord is optional in the Tiny Tapeout spec, already blank in info.yaml, and precheck passes with it empty. No RTL, firmware, or test changes.
- **Gate-level run in progress (as of that night; finished 23:54 CST, recorded in the 2026-12-19 section above).** Post-PnR simulation of test_can_node and test_ps2_perbit on the committed proj_imem2 netlist (test/gate_level_netlist.v) started under nohup at 21:21 CST. Logs: /workspace/hardening/gl_8x4_imem2_can_ps2_1218.log, /workspace/hardening/gl_8x4_imem2_test_can_node_1218.out, /workspace/hardening/gl_8x4_imem2_test_ps2_perbit_1218.out. The run ends with "GL CAN_PS2 DONE". Record the result on the next run.

### Where things stand, 2026-12-17 night (nightly run): #67 signed off and merged
- **#67 (128-word program memory per engine + CRC-15 unit) is signed off.** proj_imem2: LibreLane EXIT 0, Magic DRC 0, routing DRC 0, LVS 0, antenna 0/0, max slew 0, max cap 0, setup +4.85 ns, hold +0.247 ns (worst corners), 67.8 % utilization, 45,108 cells (logs/imem2_8x4_metrics.json). TT precheck passed (precheck_imem2.log).
- **Post-PnR GL on proj_imem2 finished Wed 2026-12-16 22:48:29 CST, all 7 suites pass:** engine 22/23 + 1 skipped by design, USB 9/9, monitor 14/14, demo 1/1, protocols 23/23, two engines 2/2, test_imem_crc 5/5. Summary: logs/gl_8x4_imem2_summary.log (from /workspace/hardening/gl_8x4_imem2.log, gl_8x4_imem2_test_dual.out, gl_8x4_imem2_test_imem_crc.out). The netlist loaded by the GL run (/workspace/gl_imem2/test/gate_level_netlist.v) has the same SHA-256 as proj_imem2/runs/wokwi/final/pnl/tt_um_harshitha_venkatesh_2204_protoemu.pnl.v, and that file is now test/gate_level_netlist.v.
- **test_can_node (4 tests) and test_ps2_perbit (3 tests) have not run at gate level (as of 2026-12-17; done 2026-12-18, see the 2026-12-19 section).** They pass on the RTL (logs/can_node_*.log, logs/ps2_pb_*.log). Together they simulate about 35.6 ms, which at the 3,000-8,000 ns/s of the GL runs is about 1.5-3.5 h, so they were not started before the merge.
- **Merge:** origin/master (c8d91d3, #72) merged into rtl/dec13-imem-crc without conflicts. Docs updated to the imem2 numbers and status: README (8x4 sign-off table, chip description, CAN node row), docs/LOCAL_HARDENING.md, docs/IMEM_CRC.md, docs/JANE_STREET_SUBMISSION.md, docs/DUAL_ENGINE.md, docs/PROTOCOLS.md, docs/info.md (128 words, 0x11 load page). Then #67 marked ready and merged into master (normal merge).
- **Design of record = two engines + 128-word memory + CRC-15 (proj_imem2, #67).** The two-engine layout (#62, 35.7 %) is the previous sign-off.
- Ranked gap list, current state: rank 1 (area) and rank 2 (concurrency) done: 20.5 % -> 35.7 % (second engine) -> 67.8 % (128-word memory + CRC-15). Rank 10 (PS/2 per-bit inhibit) done in firmware: ps2_device_pb.pe, 78 words, RTL 3/3, old-firmware negative control fails.
- Next steps: (1) run test_can_node and test_ps2_perbit at GL on the committed test/gate_level_netlist.v (about 1.5-3.5 h) and record the logs; (2) PS/2 per-bit mutation run for ps2_device_pb.pe; (3) can_node.pe on engine 0 + can_rx.pe on engine 1 together; (4) triage the 146 CAN node mutation survivors; (5) plain-language pass over README and the submission pack (rank 9); (6) 60 MHz protocol simulation (rank 4). Submission steps stay Harshitha's call: repo stays private, nothing submitted.

### Where things stand, 2026-12-14 evening (nightly run)
- **#67 layout is clean on the second try.** proj_imem2 (slew repair margin 50 %, now committed in src/config.json): EXIT 0, DRC/LVS/antenna/slew/cap 0, setup +4.85 ns, hold +0.247 ns, 67.8 % utilization, 45,108 cells (logs/imem2_8x4_metrics.json). TT precheck passed (precheck_imem2.log, 16:00 CST). Recorded in docs/LOCAL_HARDENING.md and docs/IMEM_CRC.md.
- **Post-PnR GL for imem2 not started yet**: chain_imem2_1214.sh waits for the record-only proj_imem GL (its test_protocols was about half done at 21:30 CST by sim time). Then gl_8x4_imem2.log + test_dual + test_imem_crc, ends "GL IMEM2 DONE". Merge #67 only when every suite passes; then copy the imem2 pnl netlist into test/gate_level_netlist.v and update README sign-off table.
- **Test bug fixed:** test_crc15_can_frames_check_to_zero hung forever at zero sim time (unstuffed SOF..CRC is always 2 mod 8, so the frame picker never returned and the sim timeout never fired). Four RTL copies had run about 17 h; they were stopped. Unstuffed frames now get leading zero bits (CRC-15 starts at 0, remainder unchanged). RTL test_imem_crc 5/5 in 12 s (logs/imem_rtl_test_imem_crc_1214.log). The fixed test was also copied into /workspace/gl_imem2 so the queued GL run does not hang. The old untracked logs (imem_crc_can_frames_check_to_zero.log, imem_rtl_test_imem_crc.log) are incomplete and not committed.
- Next: when "GL IMEM2 DONE" appears, check every suite, then merge #67. Open after that: PS/2 per-bit mutation run; can_node + can_rx together on two engines.

### Where things stand, 2026-12-14 morning (AE-1 sign-off run)
- **Merged:** #57 rename (b9882e0, Dec 13 21:17), **#62 two engines (3cb7262, Dec 14 morning)**, #70 Ethernet mutation score (9eacdbc). Design of record = two engines: 35.7 % utilization, 22,926 cells, DRC/LVS/antenna/slew/cap 0, setup +8.36 ns, hold +0.250 ns, precheck passed, post-PnR GL engine 22/23 (1 skip), USB 9/9, monitor 14/14, demo 1/1, protocols 23/23, dual 2/2 (logs/dual2_8x4_metrics.json, logs/gl_8x4_dual2_summary.log). test/gate_level_netlist.v is the proj_dual2 pnl netlist.
- **#67 (rtl/dec13-imem-crc, head 9e244e4, master merged in):** first layout proj_imem FAILS the slew gate (2 max-slew violations, one net in nom_slow_1p08V_125C, 2.58 vs 2.51 ns; everything else clean, 67.8 % utilization). Its GL (gl_8x4_imem.log) runs for the record only, not sign-off. Re-harden running: **/workspace/hardening/proj_imem2** (same RTL e061372, slew repair margin 50/50 instead of 30/30), chain /workspace/hardening/chain_imem2_1214.sh: harden_8x4_imem2.log -> precheck_imem2.log -> GL after "GL IMEM DONE" (gl_8x4_imem2.log, gl_8x4_imem2_test_dual.out, gl_8x4_imem2_test_imem_crc.out; ends "GL IMEM2 DONE"). If slew is still not 0: try GRT/DESIGN_REPAIR_MAX_WIRE_LENGTH 300 or a lower PL_TARGET_DENSITY in a new proj_imem3. Merge #67 only if every check passes; then copy the imem2 pnl netlist and metrics, and commit the config change to the branch.
  - Firmware on #67 (simulation): can_node.pe (4 tests incl. stuff error, 2 negative controls, mutation 166/312 + 58 asm-rejected), ps2_device_pb.pe per-bit inhibit (3 tests pass, old-firmware negative control fails). test_imem_crc: check value, random, destuff, far jump pass individually; test_crc15_can_frames_check_to_zero was still running (logs/imem_crc_can_frames_check_to_zero.log) - commit it when done.
- **Ethernet mutation:** final 79/125 (75 first run + 4/50 survivor re-run on the current test), docs/ETHERNET.md.
- Open: PS/2 per-bit mutation run; can_node + can_rx on two engines together; README "8x4 sign-off" table will need the imem numbers if #67 merges.

### Where things stand, 2026-12-15 night (nightly run)
- **Stuck GL found and cleared.** The record-only GL of the failed first #67 layout (proj_imem, run from /workspace/gl_imem) was on its last suite, test_imem_crc, from 13:12 CST. It used the old copy of the test whose CAN-frame check looks for a frame length a CAN frame never has (fixed on the branch 2026-12-14, leading-zero padding). Test 1/5 (check value 0x059E) and 2/5 (random vs. reference) passed; 3/5 ran for 8 h of CPU without ending. Because chain_imem2_1214.sh waits for "GL IMEM DONE" before starting the GL of the clean re-harden, #67's sign-off GL could never start. The hung simulator was stopped at 21:24 CST; "GL IMEM DONE" was written and the chain moved on at once.
- **Record-only GL of the failed layout (proj_imem, 2 slew violations, not sign-off):** USB 9/9, monitor 14/14, demo 1/1, protocols 23/23, dual 2/2; test_imem_crc 2/5 passed, test 3 hung on the old test bug (not a layout result), tests 4-5 not run (/workspace/hardening/gl_8x4_imem*.out).
- **#67 sign-off GL now running** on the clean re-harden (proj_imem2: DRC/LVS/antenna/slew/cap 0, setup +4.85 ns, hold +0.247 ns, 67.8 %, precheck passed), started 21:24 CST 2026-12-15 from /workspace/gl_imem2 with the fixed test. Logs: /workspace/hardening/gl_8x4_imem2.log, gl_8x4_imem2_test_dual.out, gl_8x4_imem2_test_imem_crc.out; ends "GL IMEM2 DONE". The last full GL took about 20 h, so expect results on 2026-12-16 evening or 2026-12-17. Merge #67 only if every suite passes.
- No RTL, firmware or test change tonight. Design of record stays the two-engine chip (#62).

### Where things stand, 2026-12-13 about 19:00 CST (read this first at 7 AM)
- **#57:** precheck passed. Post-PnR GL so far: engine 22/23 + 1 skipped by design, USB 9/9, monitor 14/14, demo 1/1; protocols still running (/workspace/hardening/gl_8x4_rename.log, ends "GL DONE"). If protocols passes: LOCAL_HARDENING.md precheck/GL rows, pnl netlist into test/gate_level_netlist.v, README, normal merge.
- **#62:** harden fully clean (see the 18:05 entry). precheck_dual2.log had not moved since 17:46 (KLayout DRC step) at 19:00. Check it is still alive before reading anything into it. GL waits for the rename GL. Merge after #57 only if precheck and all GL suites pass.
- **#67 (rtl/dec13-imem-crc, head 91d3f50):** RTL unchanged since e061372, which is what is being hardened. RTL sims on this branch: engine 23/23, protocols 23/23, USB 9/9, monitor 14/14, demo 1/1, dual 2/2, all in /workspace/asic-imem/logs/imem_rtl_*.log. test_imem_crc full re-run still going (imem_rtl_test_imem_crc.log; first 2 of 5 passed so far; the far-jump test passed on its own in imem_far_jump.log). Commit that log when it finishes.
  - New: firmware/can_node.pe (124 words) checks CRC-15 with the new unit, ACKs good frames, sends an error flag on a CRC or stuff error. test_can_node: 10 good frames ACKed, 3 bad-CRC frames not ACKed with an error flag; always-ACK negative control fails as it should. The CAN limit in README, JANE_STREET_SUBMISSION and PROTOCOLS is rewritten on this branch only (it depends on #67 hardware). Mutation run: /workspace/hardening/can_node_mut_1213.sh, log /workspace/asic-imem/logs/fw_mutants_can_node_1213.log, report docs/fw_mutants_can_node.md (commit both when done).
  - Layout: harden_8x4_imem.log was in the global-route repair extra iterations (45/50) at 19:00. If it fails on congestion, try lower density or the dual2 repair settings, in a new proj_ directory. Chain continues on its own to precheck_imem.log and gl_8x4_imem*.
  - Not done: PS/2 per-bit inhibit fix (not started); a stuff-error test for can_node; can_node + can_rx on engine 1 together; RTR frames with DLC > 0.
- **Ethernet mutation rerun:** still running at 19:00 (/workspace/asic-ethoe/logs/fw_mutants_eth_link_rerun_1213.log, ends "MUT DONE"). Final score = first-run kills (75) + rerun kills, out of 125. Record it in docs/ETHERNET.md when done.

### Where things stand, 2026-12-13 about 18:05 CST
- **#57 (rename):** harden clean; **TT precheck passed** (/workspace/hardening/precheck_rename.log, "Precheck passed"). Post-PnR GL running (/workspace/hardening/gl_8x4_rename.log): engine 22/23 + 1 skipped by design, USB 9/9 so far; monitor, demo, protocols to come; ends with "GL DONE". Then: precheck + GL rows into docs/LOCAL_HARDENING.md, new pnl netlist into test/gate_level_netlist.v, README table, normal merge.
- **#62 (two engines):** proj_dual2 harden **EXIT 0 and fully clean** (final/metrics.json): Magic DRC 0, routing DRC 0, LVS 0 errors, antenna 0/0, setup +8.36 ns, hold +0.250 ns, 0 setup/hold violations, **slew 0, cap 0**, utilization 35.7 %, 22,926 std cells. Precheck running (precheck_dual2.log). GL starts after the rename GL (gl_8x4_dual2.log, gl_8x4_dual2_test_dual.out). Merge after #57 if all pass; copy proj_dual2 final/metrics.json into logs/ and update LOCAL_HARDENING.md, README, DUAL_ENGINE.md, submission pack.
- **#67 (128-word memory + CRC-15, Harshitha "Yes" 5:33 PM):** branch rtl/dec13-imem-crc on top of #62; design in docs/IMEM_CRC.md. RTL so far: engine 23/23, demo 1/1, dual 2/2, CRC check value and random-vs-reference pass; protocols/USB/monitor/the rest of test_imem_crc were running (logs/imem_rtl_*.log in /workspace/asic-imem, not yet committed). CRC negative control fails as it should. Harden chain /workspace/hardening/chain_imem_1213.sh (nice): harden_8x4_imem.log in proj_imem, then precheck after dual2's precheck (precheck_imem.log), then GL after the dual2 chain (gl_8x4_imem.log, gl_8x4_imem_test_dual.out, gl_8x4_imem_test_imem_crc.out). Merge after #62 only if all pass.
- **Not done on #67:** CAN firmware that uses the CRC to check and ACK frames (CAN limit stays in the docs until then); PS/2 per-bit inhibit fix (now has room); assembler check that a cross-page jmp is preceded by far.
- **Ethernet mutation:** first run finished, 75/125 killed (docs/fw_mutants_eth_link.md in /workspace/asic-eth, run with the test before PR #65). Survivors are being re-run with the current test: /workspace/asic-ethoe/logs/fw_mutants_eth_link_rerun_1213.log, report docs/fw_mutants_eth_link_rerun.md. Record the final score from that.

Rules for the nightly run during this push: work on feature branches, merge only after local tests pass, never touch the push/dec13-rename branch until its sign-off numbers are in `docs/LOCAL_HARDENING.md`.

# Milestones to 18 Jan 2027 (rough, weekly)
| Week of | Milestone |
|---|---|
| Oct 26 | ✅ Toolchain, UART tx/rx + testbench, repo |
| Nov 2 | Clone Tiny Tapeout IHP Verilog template (ttihp-verilog-template); set `tiles: "6x4"`; wrap UART in `tt_um_*`; run GDS GitHub Action early |
| Nov 9 | Architecture spec for the programmable engine: tiny ISA (set/read pin, wait cycles, wait-pin, shift in/out, jump/loop), FIFOs, instruction memory (flops vs SRAM), host load interface |
| Nov 16 | Implement core v0 + assembler (Python); UART TX/RX as firmware, differential test vs. fixed UART models |
| Nov 23 | SPI (modes 0–3) firmware + SPI reference model and tests (cocotb random tests) |
| Nov 30 | I2C master (open-drain on uio pins, clock stretching, ACK/NACK) firmware + tests |
| Dec 7 | Synthesis/area check on IHP in CI, timing at target clock; formal properties (SymbiYosys); coverage reports |
| Dec 14 | Stretch: low-speed USB (1.5 Mbit, NRZI, bit stuffing) feasibility |
| Dec 21 | Stretch: 10BASE-T (Manchester) or JTAG/SWD as fallback stretch; holiday buffer |
| Dec 28 | Feature freeze; FPGA test if a board is available |
| Jan 4 | Tiny Tapeout wrapper final pinout, `info.yaml` docs, GDS green, precheck, gate-level sim |
| Jan 11 | Docs/writeup, demo firmware, final GDS; submit before Jan 18 via Jane Street's final form |

## Status 2026-10-29
- ✅ Template integration: tiles 6x4, info.yaml and pinout, docs/info.md.
- ✅ Core v0: ISA, assembler, and firmware for UART TX/RX, SPI master and I2C write.
- ✅ Tests: 11/11 cocotb tests pass, and the reference UART passes 341 checks.
- ✅ Yosys synth on IHP sg13g2 typ lib: 2,765 cells, 776 FFs, about 63.5k µm². That is about 9–15% of a 6x4 area, so there is room for 64-word program memory, a second engine, or USB helpers.
- ⏳ GDS/precheck: needs the GitHub Action, which runs after her OK to push. Local OpenROAD was not installable on the box (no root; conda packages are stale).
- ⏳ Next:
  - I2C read firmware
  - SPI modes 1–3 tests
  - timing at 50 MHz from the GDS run
  - gate-level sim
  - SymbiYosys properties
  - USB low-speed feasibility (Dec 14)

## Status 2026-10-30 (hardening pass)
- ✅ 64-word imem with readback; SPI modes 0–3; UART 8E1 and echo; I2C repeated-start read; random-program golden model.
- ✅ Formal: core, FIFO, and unbounded firmware proofs for UART 8E1, SPI m0–m3 and I2C. USB loopback BMC/PDR (see VERIFICATION §2.1).
- ✅ Coverage 97.2 % line / 96.3 % toggle; gate-level sim 18/18 + 4/4 on the IHP-mapped netlist.
- ✅ USB 1.1 LS/FS device, EP0 enumeration (AI-assisted, 19/20 mutants killed). Pulled in from the Dec 14 stretch.
- ✅ Area with USB is about 26 % of 6x4 post-route (estimate); clock moved to 48 MHz.
- ⏳ Needs Harshitha:
  - GitHub repo, username, and the `tt_um_<user>_protoemu` rename
  - OK to push (this runs the GDS Action)
  - review of the AI-written USB RTL
  - the final Jane Street form
- ⏳ Next engineering:
  - FPGA run with a real PC enumerating (LS first)
  - a USB interrupt/bulk endpoint bridged to the engine FIFOs
  - a USB formal proof of the device FSM
  - STA results from the Action

## Status 2026-10-30 (iteration 2: proofs, coverage, review)
- ✅ Tests: RTL 21/21 + USB 6/6 + demo 1/1. Gate-level (current netlist) 21/21 + 6/6 + 1/1.
- ✅ Coverage 100 % line / 100 % toggle, up from 97.2 / 96.3. The exclusions are listed in VERIFICATION §3.
- ✅ Formal:
  - USB FSM invariants D1–D11 unbounded (PDR).
  - USB loopback complete for 0–1 and 0–2 byte FS payloads.
  - 8-byte loopback bounded only.
  - Firmware cover tasks now PASS.
- ✅ USB line review R1–R5, fixed with regression tests. Mutation testing 22/23 (M09 equivalent, argued).
- ✅ Robustness: watchdog (cmd 0x09), I2C multi-master arbitration + clock sync, UART 8E1, SPI 0–3.
- ✅ `demo/tt_demo.py` runs unmodified in simulation. This found 2 demo bugs, both fixed.
- ✅ Area 152 k µm² (~27 % of 6x4 est.); ABC delay 2.61 ns.
- ✅ `docs/COMPETITIVE_REVIEW.md`: 12 ranked weaknesses with plans.
- ⛔ **NO-GO for publish** (her call).

## Status 2026-10-30 (iteration 3: line impairments, watchdog proof)
- ✅ Tests: RTL 22/22 + USB 7/7 + demo 1/1. Gate-level (new netlist) 22/22 + 7/7 + 1/1, pin trace identical to RTL.
- ✅ New `test_usb_line_impairments`: D+/D- skewed one clock apart on every edge plus ±0.25 %/±1.5 %/±2 % host clock drift, FS and LS.
  It found a real bug in the AI-written receiver (double resync on a skewed edge lost the first SETUP at FS -0.25 %). Fixed; mutant M24 added.
- ✅ Watchdog formal W1–W4 unbounded (k-induction). It found a real bug: lowering the limit mid-stall missed the fire for ~65 k clocks. Fixed (`>=`), regression test added.
- ✅ usb_dev D12/D13 prove the coverage-excluded bits constant. Coverage still 100 % / 100 % (264/264, 1956/1956).
- ✅ Area 10,408 cells, 1,596 FFs, 152 k µm²; ABC delay 2.37 ns.
- ⛔ **NO-GO for publish** (her call).

## Next, in priority order (from COMPETITIVE_REVIEW)
1. FPGA bring-up with real LS enumeration on a PC. Needs her OK if hardware must be bought.
2. LS-first USB positioning; external-component spec.
3. First GitHub Action run (GDS, DRC/LVS, STA, gl_test). Needs her OK to push.
4. Unbounded USB loopback for any payload length and LS (inductive invariants).
5. EP1 bulk endpoint bridged to engine FIFOs (USB-serial).
6. I2C START/STOP busy tracking (watchdog formal and the coverage-exclusion proofs are done).
7. Automated mutation over all USB expressions; synchroniser MTBF figure and CDC lint; power estimate.

## Plan to 18 Jan 2027 (from COMPETITIVE_BENCHMARK.md, 2026-10-31)
1. Monitor/checker mode (novelty A) - Nov 2-16
2. GDS/precheck/STA via TT Action - week of Nov 23 (needs her OK to push)
3. FPGA USB LS enumeration + protocol captures - Nov 16 to Dec 21 (needs board purchase OK: Tang Nano 20K $26.90 and/or TT FPGA kit EUR 90)
4. USB bulk loader / runtime protocol switch (novelty B) - Nov 30; SRAM imem - Dec 7
5. Proof-carrying firmware + coverage-guided fuzzing (C) - Dec 14; freeze Dec 28; write-up Jan 4; submit only on her OK.
Status: NO-GO for publish.

## Novelty directions (docs/NOVELTY_LITERATURE.md, 2026-10-31)
1. Monitor mode ("verifier on a chip") - Nov 2-22
2. Chip-as-fuzzer fault injection - Nov 23-Dec 6
3. Proof-carrying firmware + LLM-proposed properties - Dec 7-20
Stretch: authenticated firmware load (MIT-inspired).
Community additions: passive USB sniff + autobaud/JTAG pin-finder (Dec 1-6); P4-style protocol spec in toolchain.

## Status 2026-10-31 (Directions 1–3 built)
- Done:
  - Monitor mode, the CHK ISA, the violation latch, UART/I2C/SPI checkers, C1–C4 and M1 proofs, checker mutants (21/23 killed).
  - FUZZ flip with F1/F2 proofs, the rate test and the closed loop.
  - pcprove with a scripted proposer.
- Open:
  - An "iff" proof of each checker against an abstract protocol model.
  - More FUZZ kinds (period, drop-ACK, glitch).
  - An LLM proposer.
  - A P4-style spec generator.
  - Killing F03/F08.
  - A USB sniff mode.

## Status 2026-11-01 (Direction 2 hardened)
- ✅ FUZZ kinds flip/flipx/drop/glitch; P=0 miter proven; closed loop on monitor codes; fuzzer mutants 8/8.
- ✅ Coverage 100 %/100 % (304/304, 2404/2404). Resynth 10,895 cells, 163,559 µm².
- ✅ All formal proofs PASS (fixed fw_* induction regression with F3/I0b).
- ✅ Intermittent test_monitor failure: test-bench bug (window + protocol alias), fixed; 63/63 seeds pass.
- ✅ I2C drop-ACK closed loop (567/567, 0 false alarms).
- ⏳ ±k % period kind (deferred, needs RTL); usb.sby rerun.
- ✅ Direction 3: local LLM proposer (llama.cpp + Qwen2.5-Coder-7B, no API) built and measured: 40/131 accepted, 4/137 mutants killed (scripted 31/137). See docs/pcasm_llm_results.md.
- ✅ Direction 3 v2: grammar/few-shot/multi-sample got 16/137 kills (hybrid 32/137). Cex repair and the targeted proposer were measured and gave no gain.
- ⏳ Direction 3 next: bigger local model, repair driven by mutant results. Publish NO-GO.
- ⛔ Publish / push / submit: NO-GO until she approves.

## Status 2026-11-01 night (automated USB mutation, review #10)
- ✅ `tools/mutate_usb_auto.py` re-run on current RTL: 485/509 killed. New spec-based test `test_usb_resync_margins` (±2 % drift without skew, truncated SYNC, 2-zero preamble) kills A007/A009/A087, giving **488/509 (95.9 %)**.
- ✅ New `tools/equiv_usb_induct.py` (unbounded Yosys equiv_induct): A205, A206, A420, A071 PROVEN equivalent. New usb_dev **D15** (data packets always carry a CRC16) PROVEN unbounded, which makes A161/A162 unreachable.
- ⏳ 12 survivors are argued equivalent only (reset values, saturation, encodings, ROM pointer, A069). 3 are ±1-clock timing changes inside spec. Proving the 12 needs relational invariants; the PDR miter did not converge in 15 min.
- RTL 23/23, usb 9/9, monitor 14/14, demo 1/1; GL 22/22 (+1 skip), usb 9/9, monitor 14/14, demo 1/1. RTL change is FORMAL-only, so the netlist is unchanged.
- ⛔ Publish NO-GO.

## Repo & workflow (Nov 1 2026)
- The private remote is https://github.com/harshitha-venkatesh-2204/asic-competition (PRIVATE), and `master` is pushed. Publish is still **NO-GO**.
- GitHub Actions workflows (`.github/workflows/*`) are deferred until the gh token has the `workflow` scope. Do not push workflow files before then.
- Standing loop for daily-protoemu-chip-improvement:
  1. Make a feature branch.
  2. Push it with a normal push (never force-push master).
  3. Open a PR via cursor-github.
  4. Merge when safe: docs-only, or tests green.
- Small, focused PRs. Never make the repo public, never submit to Jane Street.

## Status 2026-11-02
- ✅ gds CI fixed (missing src/config.json): first green GDS + precheck + post-PnR GL; STA setup +6.62 ns / hold +0.11 ns at 20.8 ns; 24.4 % util (PR #14).
- ✅ Combined scripted+trace+LLM certificate (`tools/combined_cert.py`), final 2026-11-03: 32/137 combined vs 31/137 scripted-only at depth 12; LLM adds 0 unique kills.
- ⏭ Next verification step: temporal / cycle-budget properties (single-state pc invariants are saturated); deeper-BMC sweep of the 105 survivors.
- ✅ 2026-11-03: GDS hardened (CI run 41570586430): 0 max-cap violations, hold WNS +0.266 ns, setup +6.61 ns, 27.3 % util. ⏳ Next: temporal/relational properties (cycle budgets between pcs) for the timing mutants; USB 8-byte loopback proof after the receiver fix; LS formal.

## Status 2026-11-05 (deep certificate @80 + first LLM-unique)
- ✅ Packaged Nov 4 work: `tools/deep_cert.py`, `deep_report.py`, `llm_surv.py`; results under `formal/pc_deep/{d80,new,llm_surv,d80ls}/`.
- ✅ Depth-80 certificate with `cfg_edges`: **123/137** killed (was 32/137 @12). LLM unique still 0 before llm_surv overlay.
- ✅ Survivor-guided LLM (`llm_surv`) + 2 hand post-`set` constant facts rechecked the 14 survivors (`d80ls`): **126/137**, **LLM unique = 1** (`i2c_master pc38_const+1` via `ls_pc38_const_1_S1_1_5_2`, EQUIV-BOUNDED internal-state — not a pin bug).
- ✅ Both remaining DISTINGUISHABLE survivors killed by hand facts (`chk_i2c pc7_const+1`, `chk_spi_mode0 pc3_const+1`). **0 DISTINGUISHABLE left.**
- 11 survivors remain, all EQUIV-BOUNDED (10) or EQUIV-PROVED (1). Docs: `docs/COMBINED_CERT.md` deep section, `docs/DEEP_CERT.md`.
- ⛔ **NO-GO for publish** (her call). Next: do not chase EQUIV survivors as kills; optional deeper/stronger facts only if they yield DISTINGUISHABLE-class unique LLM kills on other programs, or move on to other competitive gaps.

## Status 2026-11-08 (strict attribution + depth 100)

- ✅ Deterministic post-`set` mining (`tools/postset_mine.py`) + LLM post-set few-shot (`llm_postset`) on the 14 d80 survivors (`d80ps`, strict): 128/137.
- ✅ BMC depth 100 on the 8 remaining non-proved survivors (`d100`): 7 killed at steps 80–84 → **135/137** killed; **2 survivors** (1 EQUIV-BOUNDED `chk_spi_mode0 pc35_jmp+1`, 1 EQUIV-PROVED `uart_rx pc10_jmp+1`).
- ⚠️ **LLM-unique = 0 under strict attribution** (was 1 in d80ls): the pc38 LLM kill is also found by a mined postset fact. LLM facts alone rediscover 6 kills (5 in d80ps, 1 in d100). 33 kills are of EQUIV-BOUNDED mutants (internal-state, pin effect unknown).
- ❌ Last LLM shot (2026-11-08): survivor-guided proposer (`--src llm_d100`, 4 samples) on pc35_jmp+1: 7 proposals, 5 PROVED on golden, recheck @100 (`d100l`) PASS → no kill. pc35_jmp+1 stays EQUIV-BOUNDED survivor; likely truly equivalent (next: try to prove it with equiv_induct rather than kill it).
- ✅ 2026-11-09: `chk_spi_mode0 pc35_jmp+1` **EQUIV-PROVED** (dead code; lockstep miter k-induction with dead-pc + state-lock strengthening, control mutant fails as expected). Survivors: **2, both EQUIV-PROVED → 135/135 non-equivalent killed**. LLM-unique still 0 (strict).
- Next: a harder mutant set (multi-word / operand-range / delay-field mutants) so LLM-unique has room to be non-zero; reuse the lockstep strengthening to classify new survivors.
- ⏭ Next: an honest LLM-unique number needs a held-out protocol — generate LLM facts *before* mining/hand facts on a fresh mutant set (e.g. new mutation operators beyond const+1/jmp+1/code), so non-LLM templates are not tuned to the same survivors.
- ⛔ **NO-GO for publish** (her call).

## Status 2026-11-11 (held-out mutant set v2)
- ✅ v2 mutant set (9 new operators, 222 mutants) checked with the existing fact pool at depth 40 (`v2d40`, strict): **98/222 killed, LLM-unique = 8** (chk_i2c 5, chk_spi_mode0 3), the first non-zero strict LLM-unique count, on mutants none of the facts were tuned to.
- ⏳ `llm_v2` survivor-guided proposer on the 124 v2 survivors: 6/7 programs done, 2 provisional own-kills (spi_mode0 pc12_condsw, pc14_dly-1); i2c_master running. Then `v2d80l` strict recheck at depth 80 (chained, nohup).
- ⏭ Next: after v2d80l, classify v2 survivors (lockstep miter k-induction with dead-pc/state-lock strengthening) and only then add non-LLM facts for v2.
- ⛔ **NO-GO for publish** (her call).

## Status 2026-11-13 (v2 depth-80 recheck + survivor classes)
- ✅ v2d80l strict depth-80 recheck of the 124 v2d40 survivors (all facts incl. llm_v2): +21 kills, +8 LLM-unique → **v2 = 119/222 killed, LLM-unique = 16 (strict)** (per-mutant merge, `tools/v2_summary.py`). 7 of the new 8 come from survivor-guided `llm_v2` facts (5 cross-kills), and 1 comes from a pre-v2 LLM fact.
- ✅ 103 v2 survivors classified (miter BMC 40 / k-ind 20): 65 DISTINGUISHABLE, 27 EQUIV-BOUNDED, 11 UNKNOWN (i2c_master timeouts), 0 EQUIV-PROVED. 7 uart_rx narrow-miter "proofs" were withdrawn: the wide miter (FIFO + flag) only bounds them, and its control is killed as expected.
- ⚠️ llm_v2 crashed on i2c_master (llama-server disconnect), so there are no llm_v2 facts for i2c_master.
- ⏳ llm_v2cex: LLM on the 65 DISTINGUISHABLE survivors, with miter counterexample traces, then a strict v2d80c recheck (`logs/llm_v2cex.sh`).
- ⏭ Next: i2c_master (23 DISTINGUISHABLE, 11 UNKNOWN) with cex-guided LLM; wide-miter reclassification of chk_*/uart_tx EQUIV-BOUNDED; lockstep k-induction strengthening to try to prove the bounded ones.

## Status 2026-11-14 (llm_v2cex + ISA-semantics facts)
- ❌ llm_v2cex (LLM given the miter counterexample traces, 65 DISTINGUISHABLE v2 survivors, 5 programs): 56 new PROVED facts, 0 own-kills; v2d80c strict recheck 0/62. LLM-unique stays 16.
- ✅ `tools/isa_mine.py`: per-pc ISA-semantics facts (NON-LLM template), 422/422 PROVED on golden, golden depth-80 controls PASS.
- ⏳ v2d80i strict recheck of the 103 v2 survivors with isa facts: **partial** 10/15 killed on spi_mode0/uart_tx/uart_rx → v2 **129/222 (partial)**; chk_uart/chk_i2c/chk_spi_mode0/i2c_master still running (`logs/isa_v2.sh`).
- ⏭ Next: finish v2d80i. Re-attribute the 16 LLM-unique kills with isa in the NON-LLM pool. Gap 1: give the LLM the ISA-semantics template as a few-shot, scored only on mutants that isa does not kill, or have it propose multi-instruction (path) facts, which isa cannot express.

## Status 2026-11-15 (v2d80i continued + re-attribution)
- ✅ v2d80i chk_uart 8/16 and chk_i2c 17/18 killed by isa facts; all DISTINGUISHABLE survivors of both programs are dead; the 9 left are EQUIV-BOUNDED. v2 = **154/222 (partial; was 129)**, 68 survivors, 0 counted equivalent.
- ⚠️ Re-attribution of the 16 LLM-unique kills with isa in NON-LLM (`logs/reattr16.sh`, partial 4/16): all 4 rechecked are now also killed by isa → LLM-unique **≤ 12** (was 16). chk_uart/chk_spi_mode0/chk_i2c still running.
- ⏳ Still running: v2d80i chk_spi_mode0 + i2c_master; reattr16 remaining 12.
- ⏭ Next: gap 1 — score LLM only on mutants isa can't kill (multi-instruction/path facts, e.g. loop-count and inter-wait cycle budgets); gap 2 — try proving the 9 chk_* EQUIV-BOUNDED survivors equivalent with a wider miter + dead-pc strengthening, else keep them as survivors.

## Status 2026-11-16 (v2 final numbers, except i2c_master)
- ✅ Re-attribution of the 16 LLM-unique kills done: 16/16 also killed by NON-LLM isa facts → **strict LLM-unique = 0** (16 vs pre-isa pool).
- ✅ v2d80i chk_spi_mode0 18/20 killed; the 2 left (dead pc35) **EQUIV-PROVED** by lockstep miter k-induction (control fails as expected).
- ✅ v2 = **172/222 killed + 2 EQUIV-PROVED = 174/222 (78 %)**; lower bound until i2c_master finishes. Six programs have no DISTINGUISHABLE survivor left; 14 EQUIV-BOUNDED remain.
- ⚠️ v2d80i i2c_master ended without writing results; deep_cert now checkpoints per mutant; restarted under nohup (`logs/i2cm_v2d80i.sh`, ~13 h).
- Publish-readiness thresholds (proposed): ≥3 reproducible LLM-unique kills: **NOT met (0)**; ≥ half of v2 killed or EQUIV-PROVED: **met (≥174/222)**.
- ⏭ Next: gap 1 — LLM proposes multi-instruction/path facts (loop-count, inter-wait cycle budgets) that the per-pc isa template cannot express, scored only on mutants isa can't kill; gap 2 — try k-induction proofs on the 14 EQUIV-BOUNDED survivors.
- ⛔ **NO-GO for publish** until she decides.


## Status 2026-11-17 (publish-readiness, decision day)
- ⚠️ i2c_master v2d80i died: the box restarted at 08:12 CST and 0 mutants were checkpointed. Relaunched at 21:20 CST with `--jobs 3` (`logs/i2cm_v2d80i.sh`).
- Final numbers (i2c_master pending, lower bounds): v2 **≥172/222 killed + 2 EQUIV-PROVED = ≥174/222 (78 %)**; strict LLM-unique **0**.
- Thresholds: ≥3 LLM-unique: **NOT met (0)**; ≥ half of v2 killed or EQUIV-PROVED: **met**. i2c_master can't change either verdict.
- ⏭ Next: gap 1: have the LLM propose multi-instruction/path facts that the per-pc isa template can't express, scored only on mutants that isa doesn't kill; gap 2: k-induction on the 14 EQUIV-BOUNDED survivors.
- ⛔ **Not published.** Harshitha decides.

## Status 2026-11-19 (Nov 18 leftovers merged; equivalence proofs)
- ✅ i2c_master v2d80i finished: 30/34 killed, all NON-LLM (isa). v2d120: +6 kills (uart_tx 2, uart_rx 2, chk_uart 2), all NON-LLM; its chk_uart part crashed on a sby timeout after 3/8, and deep_cert now records timeouts instead of crashing.
- ✅ +8 EQUIV-PROVED by full-state lockstep k-induction with an `lb` / `y` state invariant (`tools/equiv_lbdead.py`): 6 condsw survivors from Nov 18, plus i2c_master `pc55_condsw` and `pc38_xysw` (relaxed x-lock) on Nov 19; the controls fail as expected.
- ⚠️ llm_multi: 1 reproducible LLM own-kill (i2c_master `pc52_wpolflip`, `!(c_pc == 53) || c_lb == 1`, PROVED on golden, kills at step 74). The NON-LLM isa wait facts kill it too, so it is **not LLM-unique**. Strict LLM-unique stays **0**.
- v2: **208/222 killed + 10 EQUIV-PROVED = 218/222 (98 %)**; 4 chk_uart EQUIV-BOUNDED survivors (pc2/pc3/pc15 elvlflip, pc16 jmp-1) being rechecked at depth 92 (`logs/v2d92.sh`, partial).
- Thresholds: ≥3 strict LLM-unique: **NOT met (0)**; ≥ half of v2 killed or EQUIV-PROVED: **met (218/222)**.
- ⏭ Next: LLM-unique has almost no room left on v2. Every killable v2 mutant so far is also killed by the NON-LLM per-instruction isa template. A non-zero strict count would need a held-out set v3 built from mutations that isa cannot see: multi-word or paired mutations, swapped instruction order, or loop-bound changes that only show up across iterations. The LLM would propose on v3 before any new non-LLM template is written.
- ⛔ **Not published.** Harshitha decides.

## FIRST PRINCIPLE (Harshitha, 2026-11-20, verbatim)
> "Past winners share three traits: a complete, working design; documentation that a judge can follow; and one clear idea told well."

**The one idea:** a small programmable I/O core that can be reprogrammed for protocols it was not designed for, proven correct with mutation testing and formal proofs (AI proposes properties, formal proof decides). Every task below is checked against the three traits.

## Status 2026-11-20 (afternoon session: rules check, 8x4 plan, new firmware protocols)
### Official rules re-checked (2026-11-20, from the source)
- Source: Jane Street blog post, "Update November 9th" banner (https://blog.janestreet.com/protocol-emulator-asic-competition/), and the template repo `TinyTapeout/ttihp-verilog-template` main @ `4b1204a` (2026-10-28).
- **8x4 is confirmed**: "The maximum area is 8x4 tiles per design. This is confirmed for the March 2027 shuttle, and Tiny Tapeout says the tile sizes are final." Rules say "Set the tile size in `info.yaml` to 8x4". FAQ: no planned 8x4 pin/power-grid/floorplan changes that would force a re-harden.
- **Template main targets CMOS5L**: "Its main branch now targets CMOS5L, so you no longer need the `cmos5l` branch." Template main's `gds.yaml` uses `TinyTapeout/tt-gds-action@ttihp27a` with `pdk: ihp-sg13cmos5l`. **Our `.github/workflows/gds.yaml` is already identical** (only difference: Pages viewer is `continue-on-error`, since the repo is private). `test.yaml` is identical. Our `src/config.json` differs only in deliberate settings (CLOCK_PERIOD 20.8, hold margins, max-cap margins).
- Template `info.yaml` lists the valid sizes: 1x1, 1x2, 2x2, 3x2, 4x2, 6x2, 8x2, 3x4, 4x4, 5x4, 6x4, 8x4. 8x4 = 32 tiles ≈ 1.0 mm² nominal, about 1K logic cells per tile.
- Other FAQ points that matter to us: a 60 MHz clock is confirmed OK (we use 48 MHz). Pad I/O is about 66 MHz max, which is not measured on CMOS5L silicon yet. **Judging: "Flexibility is the main thing: can the chip be reprogrammed to support protocols it wasn't designed for?"**, then the protocols demonstrated, unique architecture, design and verification, and the write-up "weighed heavily". Submit a public repo with RTL, tests and a passing GDS/precheck, plus docs of the architecture and ISA, the toolchain and examples, and the verification write-up. Gate-level sim is strongly recommended. AI use must be described. The repo may stay private until submission.

### ⛔ Blocker found: GitHub Actions have not run since Nov 10
- Every workflow run since 2026-11-10 fails in 2–4 s without starting: *"The job was not started because recent account payments have failed or your spending limit needs to be increased."* The **last green GDS was 2026-11-09** (6x4). No GDS, precheck or GL-in-CI can run until Harshitha fixes the account's billing or spending limit. That's her decision. We don't spend, and we don't make the repo public to get free minutes.
- The RTL has not changed since 2026-11-02, so the Nov 9 GDS/precheck still matches the current RTL. Firmware-only work (like today's) doesn't need a new GDS.

### 8x4 migration plan (NOT executed this session: it can't be verified without the GDS Action)
1. **Baseline (one line):** `info.yaml` `tiles: "6x4"` → `"8x4"`; nothing else in the template changes. Run GDS + precheck + gl_test through the Action. Expect utilization to fall from about 27 % (6x4) to about 21 % (8x4) with the same RTL. Update `docs/GDS_SIGNOFF.md`, the README area/timing rows and `docs/info.md`. **Blocked by Actions billing.** A local LibreLane/OpenROAD flow was not installable on the box before (no root), and the custom-GDS action route still needs Actions.
2. **Gate:** merge 8x4 only when gds, precheck (0 errors) and post-PnR GL all pass, and the local RTL and GL suites are green.
3. **Use the area for the one idea**, in order of judging value. Each step is a separate PR and keeps every suite green:
   a. **Second engine** (concurrent protocols, which the FAQ calls a plus; for example WS2812 + UART at once), with its own pins mask and a shared host port.
   b. **Bigger program memory** (128 words, flops; or an IHP SRAM macro per Ken Pettit's walkthrough), so multi-mode firmware fits.
   c. **Deeper FIFOs** (4 → 16), which give more host-underrun margin for WS2812 and 1-Wire.
   d. **Smallest ISA additions** found while writing new protocols (see `docs/PROTOCOLS.md`, last table), for example a JMP condition "pin != last OUT bit" for CAN arbitration.
4. Every RTL change re-runs: cocotb RTL (all modules), gate-level, coverage, formal (core/FIFO/firmware), and the USB mutation set. It also needs a fresh GDS, so **3a–3d are blocked behind the same Actions blocker.**

### New protocols (firmware only, no RTL change)
- ✅ **WS2812 / NeoPixel** (`firmware/ws2812.pe`, 12 words): cycle-exact 10-tick bits. Measured 375/750/875/500 ns, inside the datasheet ±150 ns windows. `test_protocols` RTL + GL PASS (strict datasheet windows on every pulse, 8-LED chain model). Formal `fw_ws2812.sby` k-induction PASS (W1 high = 3 or 6 ticks, W2 period exactly 10 inside a byte, W3 ≥ 10 at boundaries, W4). The negative control fails as expected. Firmware mutation 42/44 killed, with 2 survivors argued equivalent (not proven).
- ✅ **1-Wire master** (`firmware/onewire.pe`, 28 words): reset/presence and 70 µs read/write slots. Tested against a DS18B20-style slave model (READ/MATCH/SKIP ROM, write and read scratchpad, CRC-8, worst-case 15 µs read hold) with datasheet timing checks, exact documented timing, and sample-point probes (13 µs / 70 µs). RTL + GL PASS. Formal `fw_onewire.sby` k-induction PASS (O1–O5: lows exactly 6/60/482, tRSTH ≥ 480, slot recovery ≥ 10; assumes the RX FIFO is never full). The negative control fails as expected. Mutation **76/84**; the 8 survivors are idle-latency only, argued equivalent.
- ✅ **PS/2 device → host** (`firmware/ps2_device.pe`, 35 words): odd parity through PC path duplication, `wait 1 CLK` inhibit before each frame. Tested against a host model (framing, parity, 40/40 µs CLK phases, DATA-change rules, inhibit). RTL + GL PASS. Formal `fw_ps2.sby` k-induction PASS (P1–P4) plus cover. The negative control (broken parity) fails on P1. Mutation **104/117**; 13 survivors not yet triaged. See `docs/fw_mutants_ps2_device.md`.
- New: `tools/fw_mutants.py` (firmware mutation runner, `JOBS=n` parallel), the `Ws2812Mon` monitor in `tools/fwinv.py`, `SIM_BUILD`/`RESULTS_XML` overrides in `test/run_cocotb.py` (for parallel runs), and `test_protocols` added to `logs/suites.sh`.
- Also recorded: the v2d92 depth-92 recheck **killed the last 4 chk_uart survivors** (all by NON-LLM isa facts). v2 is now **212 killed + 10 EQUIV-PROVED = 222/222**, and strict LLM-unique is still 0.

### ⏭ For the nightly run (continue, don't duplicate)
1. **Next protocol: SWD** (host computes the data parity; turnaround + ACK in firmware), then **JTAG** (half rate, host packs TMS/TDI pairs), then PS/2 host → device commands. Same recipe as WS2812/1-Wire/PS/2: firmware, a far-end model in `test/test_protocols.py`, RTL + GL, `tools/fw_mutants.py` (`JOBS=5 COCOTB_TEST_FILTER=<proto>`), a `tools/fwinv.py` monitor + `formal/fw_<proto>.sby` with a negative control (`FWINV_NOCHECK=1`), a docs/PROTOCOLS.md section, and a README table row. CAN needs the ISA change in docs/PROTOCOLS.md, so document it and don't hack it.
2. ~~1-Wire formal proof~~ done (`fw_onewire.sby`). ~~PS/2 device~~ done.
3. Optional: formally prove the WS2812 survivors (2) and the 1-Wire idle-latency survivors (8) equivalent (lockstep miter as in `tools/equiv_lbdead.py`).
4. **Write-up (trait 2):** rewrite the README top as a judge-facing story around the one idea, with the protocol table first and the verification summary second, and move the long research history to `docs/`.
5. 8x4: blocked until Actions billing is fixed (Harshitha). When it is, do step 1 of the plan above first.

## Status 2026-11-21 (nightly: SWD + JTAG merged, local 8x4 hardening checked)
- ✅ **ARM SWD probe** (`firmware/swd.pe`, 54 words) against an ADIv5 SW-DP + MEM-AP target model: RTL + GL PASS (2 tests). Formal `fw_swd.sby` S1–S4 unbounded PASS + negative control. Firmware mutation 129/173 recorded, 130/173 after the HALT-fill test-bench fix; 43 survivors argued equivalent (SWCLK-high stretching / trimming), none proven.
- ✅ **JTAG probe** (`firmware/jtag.pe`, 12 words) against an IEEE 1149.1 TAP model: RTL + GL PASS (2 tests). Formal `fw_jtag.sby` J1–J3 unbounded PASS + negative control. Firmware mutation **32/38** (run 2026-11-20 22:09 CST); 6 survivors argued equivalent (TCK-low stretching, reset value), none proven.
- ✅ PS/2 device survivors triaged: 107/117 with the HALT-fill fix, 10 argued equivalent.
- ✅ Full suites on `feat/nov21-swd` (`logs/suites_1121_2125.log`): RTL engine 23/23, USB 9/9, monitor 14/14, demo 1/1, protocols 11/11; gate level (synth netlist) 22/23 + 1 skipped by design, 9/9, 14/14, 1/1, 11/11.
- ✅ README judge-facing rewrite: all WIP placeholders filled with measured numbers.
- Protocols as firmware after the RTL freeze: 5 (WS2812, 1-Wire, PS/2 device→host, SWD, JTAG), 11 protocol tests, all RTL + GL green.
- ✅ 8x4 local GDS was already EXIT 0 (DRC/LVS/antenna clean, timing met); see the 2026-11-23 status below for precheck, post-PnR GL and the `info.yaml` switch.
- ⏭ Next: PS/2 host→device (WIP branch `feat/nov22-ps2-host2dev`: bidirectional device firmware, 59 words), then its formal proof; optional equivalence proofs of the argued survivors.


## Status 2026-11-23 (8x4 tile switch, local sign-off complete)
- ✅ Official TT precheck on the 8x4 GDS: `/workspace/hardening/precheck_8x4_v2.log`, EXIT 0, "Precheck passed", 2026-11-22 21:32–22:15 CST. All 10 checks passed, including KLayout SG13CMOS5L DRC. An earlier run (`precheck_8x4.log`) failed only because `yowasp-yosys` was not on PATH; `tools/precheck_local.sh` now puts the precheck venv on PATH and copies the post-PnR netlist next to the GDS.
- ✅ Post-PnR gate-level simulation on the 8x4 `pnl` netlist (`/workspace/hardening/gl_8x4.log`): engine 22/23 + 1 skipped by design (`skip=GL`), USB 9/9, monitor 14/14, demo 1/1, protocols 11/11. No failures.
- ✅ RTL / `src/config.json` in the hardened 8x4 tree are bit-identical to master (RTL unchanged since 2026-11-02).
- ✅ `info.yaml` `tiles` switched 6x4 → 8x4 on this evidence. Judge-facing numbers are in `README.md`, `docs/GDS_SIGNOFF.md` and `docs/LOCAL_HARDENING.md`.
- Honest limit: GitHub Actions is still blocked by the account spending limit, so these are local results with the same LibreLane version as the TT action, not a CI run. The 6x4 precheck log was not rerun after the script fix (it still shows the missing-tool failure); the 6x4 LibreLane flow itself was already EXIT 0 and matched the last green CI run.
- ⏭ Next: PS/2 host→device (WIP branch `feat/nov22-ps2-host2dev`, untouched in this change), then its formal proof; optional equivalence proofs of the argued survivors. Area opened by 8x4 (utilization 20.5 %) is available for a later, separate RTL change (second engine, bigger imem, deeper FIFOs) only after a fresh local GDS/precheck/GL.

## Status 2026-11-23 night (PS/2 both directions merged)
- ✅ **PS/2 device, both directions** (`firmware/ps2_device_bidir.pe`, 59 words): host → device commands with ACK plus parity/stop status byte, and device → host frames. RTL + GL PASS (`logs/suites_1123_proto.log`: protocols 15/15 RTL, 15/15 GL on the synth netlist, 2026-11-23 21:52 CST). Formal `fw_ps2_device_bidir.sby` B1–B5 unbounded PASS + cover + 2 negative controls (from 2026-11-22; firmware unchanged since).
- ✅ Firmware mutation: **171/197** in the first run (finished 2026-11-23 01:23 CST, `logs/fw_mutants_ps2_bidir.log`). Two survivors exposed test gaps. The host model now holds DATA low for 100 µs before releasing CLK on half the commands, and sends one stop-bit framing error. A survivor-only rerun (`tools/fw_mutants.py` `RERUN_SURVIVORS=`, `logs/fw_mutants_ps2_bidir_rerun.log`) kills both: **173/197**. 22 argued equivalent (start-up writes, one idle tick, start-bit/ACK-release shifts within spec), none proven. **2 real gap** (line 26 delete / pin+1): the inhibit recheck just before the start bit is neither tested nor proved (the proof assumes no host inhibit).
- Protocols as firmware after the RTL freeze: 6 (WS2812, 1-Wire, PS/2 device→host, PS/2 both directions, SWD, JTAG), 15 protocol tests. RTL unchanged since 2026-11-02, so no re-hardening was needed.
- ⏭ Next: a formal property with an inhibiting host for `ps2_device_bidir` (it should fail on the line-26 mutants; even the golden firmware has a 1-tick window between that check and the start bit, so the property must say what the device may do then); CAN scoping (see `docs/PROTOCOLS.md`).
- 📝 CAN scoped on paper (`docs/PROTOCOLS.md`, *CAN scoping*). Correction: lost-arbitration detection needs **no** ISA change (`tst TXD` / `tst RXD` + PC paths). The real blocker for a full node is the receiver ACK, which needs real-time CRC-15. Smallest ISA change: a 15-bit CRC register + 3 MISC-NOP variants (`crcclr`, `crcstep`, `crctst`). Not done (RTL frozen). Buildable now: a TX node with arbitration-loss/ACK detection + listen-only RX against a two-node wired-AND bus model.

## Status 2026-11-24 (nightly: PS/2 host-inhibit window, formal)
- ✅ New harness `formal/fw_ps2_device_bidir_inhibit.sby` (firmware and RTL unchanged): the host may inhibit CLK at any tick, for any length, outside frames. Invariant from `tools/fwinv.py ... exact ps2bi` (new `Ps2IMon`, 1410 states; the other monitors' invariants regenerate byte-identical).
  - `prove` **PASS** (k-induction, ~20 s): B0–B5 still hold with an inhibiting host; I2 a device → host frame's first CLK fall lands in an inhibit only if it is ≤ 4 ticks old (began ≤ 3 ticks before); I3 ≤ 6 for host → device frames; I4 start bit under an inhibit only if ≤ 2 ticks old.
  - `cover` **PASS**: all 5 covers reached (ages 4 / 6 / 2 at steps 13 / 10 / 11, so the bounds are tight; a frame into a 2-tick inhibit at step 13; the device sends after an 8+ tick inhibit at step 17).
  - `cex_tx` / `cex_rx` (`expect fail`): "never clocks into an inhibit that began on an earlier tick" **FAILS as expected**, counterexamples at step 12 (inhibit began 2 ticks before the fall) and step 9 (request-to-send, then re-inhibit; began 4 ticks before). Traces tabulated in `docs/ps2_inhibit_formal.md` (`tools/ps2_inhibit_cex.py`).
  - Negative controls (`negctl.sh` now takes an optional harness name): the 2 real-gap mutation survivors (2nd `wait 1 CLK` deleted; retargeted to DATA) and that wait → `nop`: all 3 **FAIL as expected** (I4). Both survivors are now killed by a proof (the mutation runner's 173/197 is unchanged; it was not re-run).
  - New finding: the host → device path has its own 1–5 tick window (request-to-send, then re-inhibit within 50 µs). Documented, not fixed.
- ✅ Regression: `fw_ps2_device_bidir.sby` prove PASS, `fw_ps2.sby` prove PASS; PS/2 protocol tests RTL **6/6 PASS** (`test_protocols`, filter `ps2`, 2026-11-24 ~21:27 CST). GL not re-run (no RTL or firmware change). Logs: `logs/ps2_inhibit_formal_1124.log`, `logs/ps2_rtl_1124.log`. The 140-step `fw_ps2_device_bidir.sby cover` re-run was still running at merge time (not a gate; firmware unchanged).
- ⏭ Next: CAN transmitter (arbitration-loss + ACK detection) + listen-only receiver firmware, no RTL change (see *CAN scoping* in `docs/PROTOCOLS.md`). Optional later: firmware re-check of CLK just before the first fall with a retry of the same byte (shrinks the TX window to 1 tick; needs 2–3 more words, 59/64 used).

## Status 2026-11-25 (nightly: CAN transmitter + listen-only receiver, firmware only)
- ✅ **CAN 2.0A** as firmware, RTL and ISA unchanged (no CRC-15 instruction): `firmware/can_tx.pe` (59/64 words) = transmitter with
  arbitration-loss detection (`tst TXD` + two equal-length PC paths) that falls back to receiving the winner, plus ACK-slot readback;
  `firmware/can_rx.pe` (16 words) = listen-only receiver (hard sync on SOF, end of frame = 7 recessive bits). 125 kbit/s at 48 MHz
  (clkdiv 23, 16 ticks/bit, sample at 75 %). The host stuffs and puts the CRC-15 in the TX stream, and destuffs/checks CRC on RX, as the
  *CAN scoping* section planned. Write-up: new CAN section in `docs/PROTOCOLS.md`; README protocol table row.
- ✅ Far-end model (`test/test_protocols.py`, `CanNode`): two-node wired-AND bus (RXD = TXD AND node, every clock) + an ISO 11898 node that
  destuffs, parses, checks CRC-15 (catalogue check value 0x059E asserted), ACKs only good frames, and can transmit/arbitrate its own frame.
  3 new tests: `test_can_tx_ack_and_crc` (5 frames incl. 8 × 0x00 stuffing, SOF-first frame, bad-CRC frame not ACKed),
  `test_can_tx_arbitration` (chip loses at ID bit 10 and receives the winner; chip wins at ID bit 1 and is ACKed),
  `test_can_rx_listen_only` (4 back-to-back frames, 3-bit intermission, engine never drives).
- ✅ Formal `formal/fw_can_tx.sby` prove **PASS** (k-induction, 80 s, 2910-state invariant from `tools/fwinv.py … exact cantx`):
  K1 only TXD driven; K2 TXD edges on one 16-tick grid; K3 TXD recessive after a lost bit, for any RXD; K4 TXD recessive after the ACK slot.
  Host assumption (stated in the harness): FIFOs serviced at the mid-frame pull/push. `formal/negctl.sh` now writes the label file for the
  mutated firmware (it wrote an empty one before; no earlier harness used labels).
- ✅ Negative controls (`logs/negctl_can_1125.sh`, `logs/negctl_can_1125.log`): NC1 keep transmitting after a lost bit → **FAILS** on K3;
  NC2 one bit a tick short → **FAILS** on K2; NC3 ACK slot not forced recessive → **FAILS** on K4. The checked Python mirror rejects all 3.
- ⏳ `fw_can_tx.sby cover` (depth 160) started 21:41 CST under nohup, still running at merge time (step ~125 at 22:07 CST; not a gate).
  Partial: cover 1 "lost arbitration, now receiving the winner" **reached at step 25** (so K3 is not vacuous under the harness
  assumptions); cover 2 "transmitted to the end, sampling the ACK slot" needs ≥ ~150 steps, result pending in `logs/fw_can_tx_cover_1125.log`.
- ✅ Tests (real counts): `test_protocols` **18/18 RTL, 18/18 GL** (synth netlist `test/gate_level_netlist.v`, `logs/suites_1125_proto.log`,
  commit 66a066a, 21:37–21:58 CST; GL 1242 s). After that one test-only commit (44fd87f: arbitration lost on bit 8 of a byte, post-stream
  byte check): CAN tests **3/3 RTL and 3/3 GL** (`logs/can_gl_1125.log`). Other suites not re-run (RTL unchanged since 2026-11-02; no
  firmware they use changed).
- ✅ Firmware mutation: `can_tx.pe` **136/186 killed** (first pass 127/186, then the 59 survivors re-run against the strengthened tests:
  9 more killed); `can_rx.pe` **42/52 killed**. Triage of the 50 + 10 survivors in the CAN section of `docs/PROTOCOLS.md` (all argued
  equivalent, none proven; one more is killed by the proof). Logs: `logs/fw_mutants_can_{tx,tx_rerun,rx}.log`, tables `docs/fw_mutants_can_*.md`.
- ✅ Nov 24 leftover recorded: the 140-step `fw_ps2_device_bidir.sby cover` finished **PASS** (all 3 covers reached at steps 90 / 93 / 94,
  11 min 47 s; `logs/ps2_bidir_cover140_1124.log`).
- Done vs pending for CAN: done = TX with arbitration-loss + ACK readback, listen-only RX, two-node bus model, RTL + GL tests, mutation
  (both programs), TX proof K1–K4 with 3 negative controls, docs. Pending = cover 2 result; a proof for the receive side (bit timing of the
  receive loop / end-of-frame rule), soft resynchronisation (needs `within` and the Y register, which the RX loop uses), a test with a
  clock mismatch or a non-ideal bus that would pin the 75 % sample point (it would kill most of the 22 sample-point survivors).
  Out of scope without an RTL change: ACKing, error frames (real-time CRC-15, see *CAN scoping*).
- ⏭ Next: read the cover 2 result; optionally a receive-loop proof (`can_rx.pe`: sample instants exactly 16 ticks apart after SOF, end of
  frame only after 7 recessive samples) with negative controls. Write-up polish for judges: one paragraph + waveform of an arbitration loss.

## Status 2026-11-26 (nightly: CAN receiver proof, arbitration waveform; formal/docs only, no RTL or firmware change)
- ✅ Nov 25 leftover: `fw_can_tx.sby cover` (depth 160) finished **PASS** (`logs/fw_can_tx_cover_1125.log`, 42 min 30 s): cover 1 "lost
  arbitration, now receiving the winner" at step 25, cover 2 "transmitted to the end, sampling the ACK slot" at **step 141**. K3 and K4 are
  therefore not vacuous under the harness assumptions.
- ✅ New proof `formal/fw_can_rx.sby` (`fw_can_rx.sv`) for the 16-word listen-only receiver `firmware/can_rx.pe`, prove **PASS by k-induction**
  (about 20 s, 1302-state generated invariant from `tools/fwinv.py … exact canrx`; `logs/fw_can_rx_prove_1126.log`). Any RXD (any bus, any
  glitch), any soft reset; one host assumption: the RX FIFO is not full when a `push` executes. Claims: R1 no pin is ever driven (listen-only);
  R2 every bus sample is 12 ticks (75 %) after the SOF edge mod 16, and consecutive samples of a frame are exactly 16 ticks apart; R3 the
  frame ends only after ≥ 7 recessive samples in a row, or right after a false SOF (the SOF sample itself recessive); R4 every pushed byte
  holds exactly 8 bits. The checked Python mirror (`canrx` monitor in `tools/fwinv.py`) passes the same claims.
- ✅ Negative controls (`logs/negctl_canrx_1126.sh`, `logs/negctl_canrx_1126.log`), each **FAILS as expected** on its own assertion line:
  NC1 drive TXD at the end of each frame → R1; NC2 first sample a tick early → R2 (phase); NC3 skip one bit after every byte (32-tick gap,
  same phase) → R2 (gap); NC4 end of frame after 6 recessive bits → R3; NC5 9-bit bytes → R4. The checked Python mirror rejects all five.
  NC3b (17-tick bits) is **inconclusive in SBY**: its reachable set is 20417 states and Yosys stops with an error on the invariant
  ("Deep recursion in AST simplifier"); the Python mirror does reject it. Found because the first NC run counted that tool ERROR as a
  "fail": `formal/negctl.sh` now requires a failed assertion in the log and prints INCONCLUSIVE otherwise (the 3 CAN TX and earlier
  negative controls did report failed assertions, so they stand).
- ✅ Receiver mutation survivors vs. the new claims (`logs/canrx_survivors_mirror_1126.log`, checked Python mirror only, not SBY): the 3
  survivors that move the sample point by one tick are rejected (R2); the other 7 (end-of-frame threshold 8, padding/idle timing) are accepted,
  as the spec allows. The README mutation counts are unchanged (42/52 is the test-suite score).
- ✅ `fw_can_rx.sby cover` (depth 200) **PASS** (`logs/fw_can_rx_cover_1126.log`, 11 min 54 s): "a real frame ended after 7 recessive
  samples" reached at step 129, "a byte of a frame pushed" at step 130. So R2–R4 are not vacuous under the harness assumption.
- ✅ Waveform for the write-up: `docs/img/can_arbitration_loss.png` (+ `.svg`), drawn by `tools/wave_can_arb.py` from the VCD of
  `test_can_tx_arbitration` (RTL sim, `logs/can_arb_vcd_1126.log`): chip 0x123 vs node 0x122, lost at bus bit 11 (the last ID bit), TXD
  released for the rest of the frame. Linked from the README and the CAN section of `docs/PROTOCOLS.md`.
- ✅ Tests (real counts): `test_protocols` **18/18 RTL, 18/18 GL** (synth netlist `test/gate_level_netlist.v`, `logs/suites_1126_proto.log`,
  21:18–21:39 CST on this branch; RTL 435 s, GL 1254 s; same CAN results as 2026-11-25). Other suites not re-run (RTL unchanged since
  2026-11-02; no firmware changed). No RTL change, so the 8x4 hardening was not re-run.
- ⏭ Next: a CAN test with a clock mismatch or a slow bus edge (pins the 75 % sample point in simulation,
  not only in the proof); keep the CRC-15 ISA change and the PS/2 per-bit-inhibit fix deferred as planned. Judge-facing polish: one short
  CAN paragraph in `docs/JANE_STREET_SUBMISSION.md` pointing at the waveform and the R1–R4 / K1–K4 proofs.


## Status 2026-11-27
- ✅ New test `test_can_rx_clock_mismatch` (`test/test_protocols.py`, test-only; the far-end `CanNode` got an optional bit time, sample
  point and rising-edge delay, defaults unchanged). The node sends 3 short frames per case to `can_rx.pe` (listen-only, 75 % sample, hard
  sync on SOF only): matched clock; node 0.4 % fast; node 1.7 % slow; every recessive edge 96 clocks (4 ticks, 25 % of a bit) late;
  0.3 % slow + edges 48 clocks late. **PASS RTL** (all frames CRC-15 OK). Golden sweep (`logs/can_mismatch_sweep_1127.log`): passes
  -0.4 % .. +1.7 %, 1/3 frames at +2.0 %. Honest limit: this is ~50-60-bit frames; a 130-bit frame tolerates ~0.2 % fast (as already stated).
- ✅ Real mutation re-run of the 10 `can_rx.pe` survivors against the new test (`logs/fw_mutants_can_rx_rerun_1127.log`): **3 killed, 7
  survived**. The 3 killed are exactly the sample-point survivors (`wait 0 RXD [1]` and `set x 7 [11]` fail the fast case, `set x 7 [9]` the
  slow case), so `can_rx.pe` is **45/52** (was 42/52). The 7 survivors (end-of-frame threshold 8, padding timing) are unchanged.
  The TX sample-point survivors (19) were not re-run (the new test only drives the receiver firmware).
- ✅ Tests (real counts, test-only change, no RTL/firmware change): `test_protocols` **19/19 RTL** (`logs/test_protocols_rtl_1127.log`, 258 s) and **19/19 GL** (synth netlist `test/gate_level_netlist.v`, `logs/test_protocols_gl_1127.log`, 1078 s; the clock-mismatch test also passes at gate level).
- ✅ Docs: README (CAN paragraph, mutation numbers), `docs/JANE_STREET_SUBMISSION.md` (CAN section), `docs/PROTOCOLS.md` (CAN evidence rows,
  limits). Limits stated: no ACK / error frames without on-chip CRC-15, stuffing and CRC by the host, hard sync only, no hardware test, local
  runs not CI sign-off (CI blocked by the account spending limit; billing untouched).
- ⏭ Next: judge-facing 1-page "idea → proof → mutation" walk-through using CAN as the worked example; or re-run TX sample-point
  survivors with a TX-side clock mismatch (node as a slow ACKer); keep CRC-15 ISA change and the PS/2 per-bit-inhibit fix deferred.

## Status 2026-11-28 (docs only, no RTL or firmware change)
- ✅ Judge-facing one-page CAN walk-through `docs/WALKTHROUGH_CAN.md` (first merged in PR #38): idea → firmware → two-node bus model →
  proofs K1-K4 / R1-R4 with covers and negative controls → mutation (TX 136/186, RX 45/52, survivors explained) → clock-mismatch test
  (0.4 % fast, 1.7 % slow, edges 25 % late pass; sweep 1/3 at 2.0 % slow; short frames only; fast-side limit not measured). Tonight: links
  to the raw proof, test and mutation logs added; limits now also state local-not-CI sign-off and the untested TX sample-point survivors.
  README now opens with "Start here: a one-page worked example"; `docs/JANE_STREET_SUBMISSION.md` links it.
- ✅ Every number in the walk-through checked against `logs/` (mutation tallies, cover steps 25/141/129, sweep table, 19/19 test lines).
- ✅ 8x4 sign-off still applies (no RTL change). Tests unchanged: `test_protocols` 19/19 RTL and 19/19 GL (`logs/test_protocols_*_1127.log`),
  not re-run since no code changed.
- ⏭ Next: TX-side timing-mismatch / slow-edge test (far node as a slow or late-edged ACKer) aimed at the 19 TX sample-point survivors;
  CRC-15 ISA change and the PS/2 per-bit-inhibit fix stay deferred.

## Status 2026-11-29 (test-only change, no RTL or firmware change)
- ✅ New test `test_can_tx_clock_mismatch` (`test/test_protocols.py`; reuses the `CanNode` bit time / sample point / rising-edge
  delay knobs from 2026-11-27, defaults unchanged). The chip transmits with `can_tx.pe`. ACK cases (chip 0x123): matched; ACKer
  0.4 % fast; ACK released 276 clocks (72 % of a bit) late. Arbitration-loss cases: chip 0x123 vs winner 0x122 (loss on bits 1..7
  of a byte) and 0x2A5 vs 0x2A4 (loss on bit 8), each matched, winner 0.4 % fast, winner 1.2 % slow. **PASS RTL.** Golden sweep and
  probe mutants: `logs/can_tx_mismatch_sweep_1129.log` (ACK OK from 0.9955x and up to 282 clk late; winner OK up to 1.2 % slow,
  fails at 1.3 %). The 72 %-late and 1.2 %-slow cases are boundary cases, stated as such.
- ✅ Real re-run of the 50 `can_tx.pe` survivors (`logs/fw_mutants_can_tx_rerun_1129.log`, `docs/fw_mutants_can_tx_rerun_1129.md`):
  **21/50 killed**: all 19 sample-point survivors, plus `set y 6` deleted on lines 53 and 61 (that deletion also moves the next
  sample one tick early). **can_tx.pe is 157/186** (was 136/186). 29 left: 8 end-of-frame count, 9 padding, 8 start-up,
  3 open-drain, 1 undriven ACK slot (fails the proof, NC3).
- ⚠ The first launch of the re-run and of the suite inherited a sweep env var (`CAN_TXMM_JSON`) from the shell and was invalid
  (every mutant "killed"); it was stopped, discarded and re-run with the env cleared (the scripts now `unset` it).
- ✅ Tests: `test_protocols` **20/20 RTL** (`logs/test_protocols_rtl_1129.log`, 359 s). **20/20 GL** (synth netlist `test/gate_level_netlist.v`, `logs/test_protocols_gl_1129.log`, 1351 s, 21:28-21:50 CST; recorded in a follow-up PR after PR #40 merged).
- ⏭ Next: the 8 end-of-frame-count survivors (a test where a 6- vs 7-recessive end of frame differs, e.g. an error/overload flag
  right after EOF, or a proof that Y = 6..8 is equivalent); keep CRC-15 ISA change and the PS/2 per-bit-inhibit fix deferred.

## Status 2026-11-30 (test-only change, no RTL or firmware change)
- ✅ New test `test_can_tx_end_of_frame` (`test/test_protocols.py`; `CanNode.eof_flag`, default off, so older tests are
  unchanged): (1) a receiver's error flag starting at EOF bit 6 (local form error at EOF bit 5, ISO 11898-1) must appear in
  the readback so the host can retransmit; (2) the same flag at EOF bit 7 arrives after the engine has halted (pins a
  **newly documented limit**: the transmitter does not check EOF bit 7); (3) chip 0x100 loses at ID bit 3 of the first
  stream byte to 0x0F8 (5 recessive ID bits follow) and still receives the winner intact. **PASS RTL.**
- ✅ Real re-run of the 29 `can_tx.pe` survivors (`logs/fw_mutants_can_tx_rerun_1130.log`, `docs/fw_mutants_can_tx_rerun_1130.md`,
  env vars unset in the script, 21:23-21:26 CST): **5/29 killed** -> **can_tx.pe is 162/186** (was 157/186). Killed: line 69
  `set y 5` (halts at EOF 5, misses the flag), line 34 `set y 6` deleted (Y = byte counter 4 ends the frame inside the
  winner's ID: the old "RTR/IDE are dominant" argument was wrong), and 3 padding mutants (76 delete / nop, 79 delete).
- 24 left: 6 end-of-frame count, argued (lines 34/53 ±1 equivalent for frame-caused losses: next dominant bit resets Y,
  stuffing caps recessive runs at 5; line 61 ±1 only for unacknowledged frames, harmless), 6 padding timing, 8 start-up,
  3 open-drain, 1 undriven ACK slot (fails the proof, NC3).
- ✅ Tests: `test_protocols` **21/21 RTL** (`logs/test_protocols_rtl_1130.log`, 294 s). **21/21 GL** (synth netlist `test/gate_level_netlist.v`, `logs/test_protocols_gl_1130.log`, 1181 s, 21:23-21:43 CST; finished after PR #43 merged, recorded 2026-12-01).
- Docs: README (score, suite count, known limit), WALKTHROUGH_CAN (sections 1, 3, 5, 7), PROTOCOLS (two new rows),
  HISTORY, JANE_STREET_SUBMISSION (21/21, CAN 6/6, limit).
- ⏭ Next: the EOF-bit-7 limit is a small firmware fix (Y = 7 in the receive loop after a dominant ACK, host reads one more
  byte), needs a re-run of the can_tx proof and mutation; or a judge-facing pass on the 17 "harmless" can_tx survivors
  (start-up / open-drain / padding timing). CRC-15 ISA change and the PS/2 per-bit-inhibit fix stay deferred.

## Status 2026-12-01 (firmware-only change: can_tx.pe EOF bit 7; no RTL change)
- ✅ GL record: `test_protocols` **21/21 GL** for the 2026-11-30 firmware (`logs/test_protocols_gl_1130.log`, 21:23-21:43 CST)
  committed; README, WALKTHROUGH_CAN and JANE_STREET_SUBMISSION no longer say "pending".
- ✅ **EOF-bit-7 fix** (`firmware/can_tx.pe`, receive loop line 71: `set y 6` -> `set y 7`; **59 words before and after**, 64
  max). A dominant bit now resets the recessive-run counter to 8 in a row, so after a dominant ACK the engine reads the ACK
  delimiter + EOF bits 1..7 and a dominant EOF bit 7 (ISO 11898-1: the frame is valid for the transmitter only after bit 7)
  reaches the host. The host already reads until HALT, so it simply gets one more byte. A recessive ACK slot still starts at
  Y = 6 (ends at EOF bit 5; unacknowledged, the host retransmits anyway). The known limit is removed from README/walk-through.
- ✅ Tests: `test_can_tx_end_of_frame` case (2) now requires the EOF-7 flag in the readback (was: pinned the limit); ACK-byte
  checks in `ack_and_crc`, `arbitration`, `clock_mismatch` expect the extra byte. `test_protocols` **21/21 RTL**
  (`logs/test_protocols_rtl_1201.log`, 328 s, 21:20-21:26 CST).
- ✅ Formal: `formal/fw/can_tx.hex` + invariant regenerated (3292 states); `fw_can_tx.sby` prove **PASS**
  (`logs/fw_can_tx_prove_1201.log`, 93 s).
- ✅ GL: `test_protocols` **21/21 GL** with the fix (synth netlist `test/gate_level_netlist.v`, `logs/test_protocols_gl_1201.log`,
  1418 s, 21:20-21:44 CST).
- ✅ Negative controls re-run on the fixed firmware (`logs/negctl_can_1201.sh`, `logs/negctl_can_1201.log`): NC1 (keep
  transmitting after a lost bit), NC2 (one bit 1 tick short) and NC3 (ACK slot not forced recessive) all **FAIL as expected**.
- ⏳ Running at merge time (under nohup, not a gate): full `can_tx.pe` mutation re-run, all mutants, env vars unset
  (`logs/dec01_runs.sh` -> `logs/fw_mutants_can_tx_1201.log`, `docs/fw_mutants_can_tx_1201.md` when done; 87/186 evaluated at
  21:52 CST); `fw_can_tx.sby cover` depth 160 (`logs/fw_can_tx_cover_1201.log`, started 21:23 CST). The last complete score
  is 162/186 (firmware before the fix).
- Docs: README (limit, test logs, GL), WALKTHROUGH_CAN (sections 3, 4, 5, 7), PROTOCOLS (test row + new fix row), HISTORY,
  JANE_STREET_SUBMISSION (GL 21/21, limit).
- ⏭ Next: record the full can_tx mutation score from `logs/fw_mutants_can_tx_1201.log` and the cover result; triage any new
  survivors on lines 36/55/63/71 (the end-of-frame count) against the EOF-7 case; then the judge-facing pass on the
  "harmless" can_tx survivors (start-up / open-drain / padding timing). CRC-15 ISA change and the PS/2 fix stay deferred.

## Status 2026-12-02 (docs and logs only; no RTL, firmware or test change)
- ✅ `fw_can_tx.sby cover` (depth 160) on the 2026-12-01 firmware **PASS** (`logs/fw_can_tx_cover_1201.log`, 46 min 43 s, done 22:21 CST
  Dec 1): lost arbitration reached at step 25, ACK slot at step 141 (same as 2026-11-25). K3/K4 stay non-vacuous after the fix.
- ✅ Full `can_tx.pe` mutation run on the fixed firmware, all 186 mutants, env vars unset (`logs/fw_mutants_can_tx_1201.log`,
  `docs/fw_mutants_can_tx_1201.md`, done 22:42 CST Dec 1): **158/186 killed** (was 162/186 on the old firmware, survivor re-run).
  All 24 old survivors still survive; undoing the fix (line 71 `set y 7` -> 6) is killed. 4 old kills now survive: line 78
  `jmp x-- pad` deleted / nop, line 81 `in RXD msb` deleted (padding), line 71 `set y 7` -> 8. Reason: PUSH does not clear the ISR,
  so the pushed byte is the last 8 samples, and since the fix an ACKed frame ends with 8 recessive samples, so the last byte is 0xFF
  with or without padding; they differ only if the bus goes dominant in intermission bits 1-2 (overload flag). **Argued equivalent,
  not proved.** Not a new test gap; the score is reported as 158/186.
- Docs: README (TX score -> 158/186 with link), WALKTHROUGH_CAN (section 4 cover link, section 5 current score + the 4 survivors),
  PROTOCOLS (score row, fix row, new full-run row), HISTORY.
- ⏭ Next: (a) the 3-word padding in `can_tx.pe` is now dead code (59 -> 56 words); removing it is a firmware change that needs
  test_protocols RTL + GL, the can_tx proof, negative controls and a mutation run, so do it on a night with room for those runs;
  (b) or a judge-facing equivalence check (proof or Python mirror) for the end-of-frame/padding survivors under "no overload flag".
  CRC-15 ISA change and the PS/2 per-bit-inhibit fix stay deferred.

## Status 2026-12-03 (new check script and docs; no RTL, firmware or test change)
- ✅ End-of-frame check of the 4 can_tx survivors new since the EOF-7 fix (PLAN 2026-12-02 next step (b)):
  `tools/can_tx_eof_equiv.py`, RTL simulation (Icarus) of the firmware, the 4 mutants and a control (`set y 7` -> 6) side by
  side; 10 frames (2 won, 8 lost, all 8 byte alignments of the end) x all 4096 levels of the 12 bits after the CRC delimiter =
  40,960 runs, about 4 min on 8 cores (`logs/can_tx_eof_equiv_1203.log`, `.json`, done 21:31 CST). Legal end: line 78
  deleted / `nop` (one program) and line 81 deleted **0/40 differ**; they differ only with an overload flag (38/120) or an
  error flag (282/40,800). Line 71 `set y 7` -> 8 **6/40 differ**: after a lost arbitration whose 8th recessive bit ends a
  byte, the host gets one extra byte. **Not equivalent: the 2026-12-02 argument was wrong for it.** Control 8/40 differ.
  Simulation of 10 frames, not a proof. Score stays **158/186**; 3 listed as shown equivalent on a legal bus, separately.
- Docs: new `docs/can_tx_eof_equiv_1203.md`; note in `docs/fw_mutants_can_tx_1201.md`; WALKTHROUGH_CAN section 5; README
  CAN row; PROTOCOLS (new row); HISTORY.
- ⏳ Nothing running.
- ⏭ Next: (a) test-only: a lost-arbitration case whose frame end falls on a byte boundary (winner 0x3E5 with 7 bytes, ACKed; or 0x730 [0x0F,0xF0] or
  0x71E with 8 bytes, unACKed; chip 0x7F0 [01 02], data in the JSON), checking the exact byte count; should kill
  `set y 7` -> 8 (159/186); needs a test_protocols RTL run and a re-run of that mutant. (b) Remove the dead 3-word padding
  (firmware change: RTL + GL, proof, negative controls, mutation run). CRC-15 and the PS/2 per-bit-inhibit fix stay deferred.

## Status 2026-12-04 (test-only change; no RTL or firmware change)
- ✅ PLAN 2026-12-03 next step (a): `test_can_tx_end_of_frame` case 4: chip 0x7F0 [01 02] loses to 0x730 [0F F0] (unACKed), and
  the frame's 8th recessive bit is readback bit 63 (end of byte 8). New helper `can_lost_readback_len` checks the exact readback
  length after every lost arbitration (also added to `test_can_tx_arbitration` cases 1 and 3 and end-of-frame case 3).
- ✅ Firmware: both CAN TX tests PASS (`logs/can_tx_eof_tests_golden_1204.log`). Mutant line 71 `set y 7` -> 8: 9 bytes instead
  of 8, `test_can_tx_end_of_frame` FAIL, so **killed** (`logs/can_tx_mutant_y8_1204.log`). Control `set y 7` -> 6: all 4 CAN TX
  tests FAIL (`logs/can_tx_mutant_y6_control_1204.log`). Tests only got stricter, so the score is **159/186**.
- ✅ `test_protocols` **21/21 RTL** (`logs/test_protocols_rtl_1204.log`, 21:19-21:23 CST).
- ✅ GL: `test_protocols` **21/21 GL** on the synth netlist (`logs/test_protocols_gl_1204.log`, 21:19-21:39 CST).
- ⏳ Started under nohup (not a merge gate): full `can_tx.pe` mutation re-run, all 186, against the new tests
  (`logs/dec04_runs.sh` -> `logs/fw_mutants_can_tx_1204.log`, `docs/fw_mutants_can_tx_1204.md`). Expect 159/186; record the real number.
- Docs: README CAN row (159/186), WALKTHROUGH_CAN section 5 ("Closed on 2026-12-04", remaining 27), PROTOCOLS (score + new row),
  fw_mutants_can_tx_1201 note, can_tx_eof_equiv_1203 next step, HISTORY.
- ⏭ Next: record the full re-run; then (b) remove the dead 3-word padding (firmware change: RTL + GL, proof, negative controls,
  mutation run), or point `tools/can_tx_eof_equiv.py` at the 4 older end-count survivors (`set y 6` -> 5/7 at lines 36 and 55).
  CRC-15 and the PS/2 per-bit-inhibit fix stay deferred.
## Status 2026-12-05 (check script and docs; no RTL, firmware or test change)
- ✅ Full `can_tx.pe` re-run against the 2026-12-04 tests finished (`logs/fw_mutants_can_tx_1204.log`, `docs/fw_mutants_can_tx_1204.md`,
  done 23:46 CST Dec 4): **159/186 killed**, as expected (27 survivors = 24 old + 3 padding).
- ✅ PLAN 2026-12-04 next step: `tools/can_tx_eof_equiv.py` now takes any number of cores and `SET=endcount`, which checks the 6
  older end-count survivors (`set y 6` -> 5/7 at lines 36, 55, 63). 18 frames (2 won; 8 lost on bits 1-7 of a byte by 0x7F0 [01 02];
  8 lost on bit 8 by 0x7FF [55]; all 8 frame-end alignments in each group) x 4096 end patterns = 73,728 RTL runs, 12 min on 8 cores
  (`logs/can_tx_endcount_equiv_1205.log`, `.json`, 21:20-21:32 CST). Lines 36/55: **identical** bytes and timing in every run.
  Line 63: same bytes on every legal and overload pattern; differ only with an error flag at EOF 5 (-> 5) or EOF 6 (-> 7) after an
  unACKed frame. Control differs on legal patterns. Reachability control `tools/can_tx_endcount_reach.py` (`set y 6` -> 0): lines
  36 and 55 change the bytes in 4/8 of their frames. **The 2026-11-30 argument holds for all 6; simulation, not proof.** Score stays 159/186.
- ✅ Regression: default `SET=eof` reproduces the 2026-12-03 tally exactly (40,960 runs, same JSON tally).
- Docs: new `docs/can_tx_endcount_equiv_1205.md`; WALKTHROUGH_CAN section 5; README CAN row (9 shown equivalent by simulation);
  PROTOCOLS (2 new rows); HISTORY.
- ⏳ Nothing running.
- ⏭ Next: (a) remove the dead 3-word padding in `can_tx.pe` (59 -> 56 words; firmware change: test_protocols RTL + GL, can_tx
  proof, negative controls, mutation run started under nohup); or (b) the 6 padding-timing / 8 start-up / 3 open-drain survivors:
  a cheap judge-facing check like tonight's. CRC-15 and the PS/2 per-bit-inhibit fix stay deferred.

## Status 2026-12-06 (docs only; no RTL, firmware or test change)
- ✅ `docs/WALKTHROUGH_CAN.md` section 5 rewritten for a one-minute read: a table of the current transmitter result (186 mutants:
  **159** killed by tests; 9 shown equivalent on a legal bus by exhaustive RTL simulation of the end-of-frame patterns, 3 padding +
  6 end-count, simulation not proof; 1 escapes the tests but fails proof K4, undriven ACK slot; 17 argued harmless, not proved:
  6 padding timing, 8 start-up, 3 open-drain), four bullets on what it found (bit-8 arbitration test gap; 19 sample-point mutants
  killed by the clock-mismatch test; 5 killed by the end-of-frame error flag; the wrong "harmless" argument for `set y 7` -> 8,
  found by the exhaustive check and closed by the byte-count test), one receiver line (45/52) and one dead-padding sentence.
  Every number re-checked against `logs/fw_mutants_can_tx_1204.log` (159/186, 27 survivors by line),
  `docs/can_tx_eof_equiv_1203.md`, `docs/can_tx_endcount_equiv_1205.md`, `logs/negctl_can_1201.log` (NC3 fails as expected) and
  `logs/fw_mutants_can_rx_rerun_1127.log` (3/10 more killed: 45/52). All matched.
- ✅ The dated paragraphs (2026-12-03 check, 2026-12-04 close, 2026-12-05 check, survivor arguments) moved word for word to
  `docs/HISTORY.md` ("CAN transmitter mutation testing: dated record"), with a short 2026-12-06 HISTORY entry. The link in
  `docs/can_tx_endcount_equiv_1205.md` that pointed at the old argument now points there.
- ✅ Stale numbers fixed: the one-minute summary said 162/186 (old firmware) and "the first five also at gate level"; now 159/186
  with the breakdown, and all six CAN tests pass at gate level (`logs/test_protocols_gl_1204.log`). Section 3 cites the
  2026-12-04 RTL and GL runs. README CAN row cites the 2026-12-04 full run. All relative links in the walk-through, HISTORY,
  README and the 1205 doc resolve (quick script, files and anchors).
- ⏳ Nothing running.
- ⏭ Next: (a) remove the dead 3-word padding in `can_tx.pe` (59 -> 56 words; firmware change: test_protocols RTL + GL, can_tx
  proof, negative controls, mutation run); or (b) a cheap judge-facing check of the 6 padding-timing / 8 start-up / 3 open-drain
  survivors, like the 2026-12-03/05 simulations. CRC-15 and the PS/2 per-bit-inhibit fix stay deferred.

## Status 2026-12-07 (firmware-only change: can_tx.pe drops the dead end padding; no RTL change)
- ✅ `firmware/can_tx.pe` 59 -> **56 words**: the end-of-frame padding loop (`jmp x-- pad`, `in RXD msb`, `jmp eof`) is gone;
  `eof:` is now `push` + `halt`. The 2026-12-03 exhaustive end-of-frame simulation had shown the padding was dead on a legal
  bus since the 2026-12-01 fix (`push` keeps the shift register, so the last byte is the last 8 samples: `0xFF` after an ACKed
  frame). Header comment updated: the last RX byte is the last 8 samples, its top bits repeat the tail of the byte before.
  8 words of program memory are now free for the transmitter (was 5).
- ✅ Gate, all on the 56-word firmware (`logs/dec07_runs.sh`):
  - `fw_can_tx.sby prove`: PASS, k-induction (`logs/fw_can_tx_prove_1207.log`; reachable-state invariant 3,232 states).
  - `fw_can_tx.sby cover`: PASS, both covers reached (lost arbitration at step 25, full frame to the ACK slot at step 141, same as 2026-12-01) (`logs/fw_can_tx_cover_1207.log`).
  - negative controls NC1/NC2/NC3: all three FAIL AS EXPECTED (K3, K2, K4) (`logs/negctl_can_1207.log`).
  - test_protocols RTL **21/21** (`logs/test_protocols_rtl_1207.log`) and gate-level (synth netlist) **21/21**
    (`logs/test_protocols_gl_1207.log`), all six CAN tests included.
- ✅ Full can_tx mutation run on the 56-word firmware finished 22:45 CST 2026-12-07: **156/177 killed** (`logs/fw_mutants_can_tx_1207.log`, `docs/fw_mutants_can_tx_1207.md`; recorded 2026-12-08).
- ⏭ Next: triage the 3 new tail survivors (lines 79-80: `push [1]`, `halt` deleted/`halt [1]`), then the
  8 start-up / 3 open-drain survivors. CRC-15 and the PS/2 per-bit-inhibit fix stay deferred.

## Status 2026-12-08 (docs only; no RTL, firmware or test change)
- ✅ 1207 full mutation run recorded: **156/177 killed** on the 56-word can_tx (was 159/186 on 59 words). 21 survivors (was 27): 8 start-up,
  3 open-drain, 6 end-of-frame count (simulation-equivalent), 1 fails proof K4, 3 new tail survivors (lines 79-80) **not yet triaged**.
  README, WALKTHROUGH_CAN section 5 and PROTOCOLS updated. Branch `feat/dec07-can-tx-drop-padding` PR'd and merged.
- ⏭ Next: triage the 3 tail survivors; then start-up / open-drain; CRC-15 and PS/2 per-bit-inhibit stay deferred.

## Status 2026-12-09 (docs + tool; no RTL, firmware or test change)
- ✅ The 3 untriaged tail survivors of the 56-word can_tx (lines 79-80) triaged by simulation: `tools/can_tx_eof_equiv.py` gained `SET=tail`
  (golden + 3 mutants + control `set y 7` -> 6; 10 frames x 4096 end patterns = 40,960 runs each, 21:28-21:41 CST, `logs/can_tx_tail_equiv_1209.log/.json`).
  `halt` deleted: identical in all runs, and it is the same 64 words as the golden (host pads unused words with HALT). `halt [1]`: identical incl. timing.
  `push [1]`: same bytes/flag/pins in all runs, HALT status one tick later. Control differs, so the check can see a change. Simulation, not proof.
  Score unchanged: **156/177** (no test change). New `docs/can_tx_tail_equiv_1209.md`; WALKTHROUGH_CAN section 5, README CAN row and PROTOCOLS updated;
  stale README "mutation re-run in progress" fixed.
- Note: SET=eof / SET=endcount of the tool still refer to the old 59-word line numbers (documented in the new doc).
- ⏳ Nothing running.
- ⏭ Next: start-up (8) / open-drain (3) survivors cheap check, or the TX slow-edge sample-point test; README polish. CRC-15 and PS/2 fix stay deferred.

## Status 2026-12-10 (docs + tool; no RTL, firmware or test change)
- ✅ The 8 start-up and 3 open-drain survivors of the 56-word can_tx triaged by simulation: `tools/can_tx_eof_equiv.py` gained `SET=startup`, and now also hashes the resolved TXD
  bus level and the driver (OE) level from SOF to HALT (10 frames x 4096 end patterns = 40,960 runs per mutant, 21:37-21:57 CST, `logs/can_tx_startup_equiv_1210.log/.json`).
  Bus level identical in every run for all 11. The 6 delay mutants (lines 24-29 `[1]`) only start the frame one tick later (HALT +1 tick). `set oe` deleted / -> 0 and open-drain line 30:
  identical in everything incl. timing. Open-drain lines 41 and 66 release the driver instead of driving recessive: bus level identical only with a TXD pull-up, which the repo
  does not document for the real transceiver (assumption to confirm). Control `set y 7` -> 6 differs in 40,896 runs. Simulation, not proof.
- Score unchanged: **156/177** (no test change). New `docs/can_tx_startup_equiv_1210.md`; README CAN row, WALKTHROUGH_CAN section 5 and PROTOCOLS updated.
- Honest note: a first run compared a fixed-length hash and showed the 1-tick shift as a difference; fixed to stop at HALT and re-run (documented in the doc).
- ⏳ Nothing running.
- ⏭ Next: TX slow-edge / far-end clock mismatch test for sample-point mutants; document the TXD pull-up assumption in the pinout; README polish. CRC-15 and PS/2 fix stay deferred.

## Status 2026-12-11 (docs only; no RTL, firmware, test or tool change)
- Checked the plan item "TX slow-edge test for sample-point mutants": nothing is left to target. All 19 sample-point mutants of can_tx.pe were killed on 2026-11-29 by `test_can_tx_clock_mismatch` (slow recessive edges and clock ratio cases are in it). The 21 survivors (156/177) are the EOF-count Y mutants (6), start-up/open-drain (11), the ACK-slot `set pin TXD 1` delete (line 61, fails the proof) and the end of the program (lines 79, 80: 3). None moves a sample point. So no new test was written, and the mutant run was not repeated (nothing changed; score stays **156/177**).
- Did the smaller item instead: documented the TXD pull-up assumption. The firmware drives TXD push-pull from `set oe TXD 1` to HALT, so the frame needs no pull-up; a 10 kOhm pull-up to 3.3 V is assumed for undriven times (power-up, reset, monitor mode), and the open-drain survivors (lines 41, 66) are harmless only with it. Edited docs/info.md (external hardware), docs/PROTOCOLS.md (CAN pins), README Known limits, WALKTHROUGH_CAN section 7.
- Tests: RTL protocol suite re-run: 21/21 PASS (logs/test_protocols_rtl_1211.log, 21:15-21:30 CST). Gate-level not re-run (no RTL/test change; last GL result unchanged).
- Not confirmed: whether the chosen transceiver has an internal TXD pull-up (datasheet not checked). Needs a board.
- Next: CRC-15 and PS/2 fix stay deferred; FPGA/board is the only way to close the pull-up assumption.
