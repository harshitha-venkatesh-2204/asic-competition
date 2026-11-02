# Triage of the automated USB mutation survivors (2026-11-01)

Campaign: tools/mutate_usb_auto.py, 509 operator mutants of src/usb_phy.v + src/usb_dev.v, re-run on
2026-11-01 on the current RTL and tests: 485 killed, 24 survived (logs/usb_mut_auto_nov1.log). This
note classifies the 24. Nothing here is claimed as proven unless the "evidence" column says PROVEN.

## What was done

1. **New test `test_usb_resync_margins`** (test/test_usb.py), written from the USB spec / the
   documented design rule, not from the RTL:
   - full FS and LS enumeration with the host bit rate off by +-2 % and **no** D+/D- skew. Until now
     clock error was only exercised together with skew, so the clean-edge resync path had no test;
   - SYNC truncated by 0/2/3/4 bits (hubs may drop up to 4 SYNC bits) must still be answered;
   - a 2-zero preamble (idle J, K, J, J, then a valid IN token with its levels flipped) must not start
     a packet (design rule in usb_phy.v: a SYNC needs >= 3 zero bits).
   It kills **A007, A009** (clean J<->K edges never re-time the sampler: enumeration fails at +-2 %)
   and **A087** (SYNC accepted after 2 zeros). Confirmed by
   `tools/mutate_usb_auto.py --only <24 ids>` on the full USB suite
   (logs/usb_mut_auto_rerun_survivors_nov1.log: KILLED 3, SURVIVED 21; control run passes).
2. **New unbounded formal equivalence tool `tools/equiv_usb_induct.py`** (Yosys equiv_make +
   equiv_simple + equiv_induct, rst_n/en/ls/D+/D- free in every step). PROVEN = every same-named
   signal, incl. all registers and outputs, equal in every cycle (0 unproven $equiv cells). Sanity:
   killed mutants A001/A006 are reported NOT PROVEN. Log: logs/usb_equiv_induct_nov1.log.
   The older PDR miter (tools/equiv_usb_mutant.py) did not finish A073 within ~15 min and was stopped.
3. **New formal property D15** in src/usb_dev.v (formal/usb_dev.sby prove, abc pdr, PASS, unbounded):
   every data packet the device sends has CRC16 enabled (`!tx_start || tx_len == 0 || tx_crc`,
   `!resp || rlen == 0 || rcrc`).

## Result: 488/509 killed (95.9 %), 21 survivors

| id | mutation | class | evidence |
|---|---|---|---|
| A205 | `b7 > size` -> `>=` | equivalent | PROVEN (equiv_induct) |
| A206 | `rem > 8` -> `>=` | equivalent | PROVEN (equiv_induct) |
| A420 | `rem > 8 ? 8` -> `rem > 7 ? 8` (rem==8 gives 8 either way) | equivalent | PROVEN (equiv_induct) |
| A071 | skew_tail `line != 0` -> `line != 3` (only differs when line == pline, where edge_ is 0 anyway) | equivalent | PROVEN (equiv_induct with rx.skew_tail itself excluded; all registers/outputs compared) |
| A161, A162 | usb_tx: phase after the data bytes when crc_en = 0 | equivalent at the usb_dev boundary | D15 PROVEN (unbounded): usb_dev never starts a non-empty packet with crc_en = 0, so the branch is unreachable; the remaining step is an argument |
| A073-A076 | usb_rx c5/c16 reset value | equivalent at the boundary (argued) | every entry to st=1 reloads c5/c16 (usb_phy.v:80); crc5_ok/crc16_ok are only consumed at pkt_end, which needs st=1. Not formally proven (needs a relational invariant; equiv_induct fails on the reset step as expected) |
| A119, A120 | usb_tx c16 reset value | equivalent (argued) | c16 is reloaded on every `start` before busy goes high |
| A084 | `zeros` saturates at 6 instead of 7 | equivalent (argued) | zeros is only compared with `>= 3` |
| A369 | byte counter `n` saturates at 14 instead of 15 | equivalent (argued) | n is only compared with 0, 1, 3, 11 and indexes bytes 0..8 |
| A403, A407 | T_NONE / T_OUT re-encoded (0->3, 2->3) | equivalent (argued) | the three token encodings stay distinct; pure state re-encoding (D11 then refers to a different value, so the mutant would fail formal, not simulation) |
| A483 | GET_STATUS ROM pointer 36 -> 35 | equivalent at the boundary (argued) | ROM bytes 35, 36, 37 are all 0 and GET_STATUS returns at most 2 bytes |
| A069 | skew_tail ignores `ppline != 0` | not distinguishable by legal traffic (argued) | only changes the sampler phase when the line leaves an SE0 of >= 2 clocks (EOP, reset, keep-alive); the next SYNC's first edge re-times it before any sampled bit is used. Would matter with a >= 2-clock D+/D- skew, which is outside the modelled line |
| A428, A431 | bus-reset SE0 threshold 1 clock (21 ns) shorter | distinguishable, inside spec tolerance | reset detect stays ~5.3 us (spec: the host holds reset >= 10 ms and a device may treat SE0 > 2.5 us as reset; an LS keep-alive is 2 bit times = 1.3 us); only a test pinned to the exact clock count could kill these |
| A432 | bus turnaround 1 clock longer | distinguishable, inside spec tolerance | reply gap stays inside 2..6.5 bit times (checked on every reply by the UsbHost model; D14) |

Score excluding the 11 survivors that are proven or argued equivalent would be higher, but it is not
reported as a headline because only 6 of them (A205, A206, A420, A071 + A161/A162 via D15) have formal
evidence; the others rest on the arguments above.
