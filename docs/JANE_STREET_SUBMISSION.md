# Jane Street protocol-emulator ASIC competition: submission pack (DRAFT, not submitted)

Status: **not submitted, not pushed.** Jane Street has not yet published the final submission form.
Every external step below needs Harshitha's explicit OK.

## One-paragraph pitch
ProtoEmu is a 6x4-tile Tiny Tapeout chip on IHP 130 nm. It pairs a PIO-style programmable bit-bang engine with a
hardware USB 1.1 device:
* The engine's protocols are firmware. UART (8N1 and 8E1), SPI master modes 0–3, and I2C with repeated-start reads and
  clock stretching all run on the same silicon, loaded over SPI from the demo board's RP2040.
* The USB device runs at low or full speed and enumerates through endpoint 0.

The verification goes past simulation:
* The firmware itself is formally proven, unbounded, to emit correct UART, SPI and I2C waveforms while running on the real core RTL.
* The gate-level netlist matches the RTL pin-for-pin over 15,000 clocks.
* The AI-written USB block was checked with independent models and published vectors, and 19 of 20 seeded errors were caught; the survivor is provably equivalent.

## What a judge can verify in 10 minutes
| claim | where | command |
|---|---|---|
| 22 simulation tests pass | `test/` | `cd test && python run_cocotb.py && TESTMOD=test_usb python run_cocotb.py` |
| firmware proofs | `formal/fw_*.sby` | `sby -f formal/fw_uart.sby` |
| USB seeded errors | `docs/usb_mutants.md` | `python3 tools/mutate_usb.py` (several minutes) |
| gate-level equals RTL | `test/rtl_pin_trace.json` | `GATES=yes ... python run_cocotb.py` |
| area | `synth/stat.txt` | `tools/synth.sh` |

## AI usage statement (for the form)
An LLM agent wrote most of the RTL, tests and proofs under Harshitha's direction. It produced the whole USB block
in one session (2026-10-30). Acceptance was gated on checks the generated code could not satisfy by construction:
* independent Python models
* published USB known-answer vectors
* mutation testing
* formal proofs

`docs/AI_USB.md` lists the bugs caught this way. One of them was in the AI's own checker.

## Checklist before submitting (each needs her OK)
1. Choose the GitHub account, rename `top_module` to `tt_um_<github-user>_protoemu`, and fill `author`/`discord` in `info.yaml`.
2. Review the USB RTL by hand; we recommend a read of `usb_dev.v` at minimum.
3. **Public push** to a GitHub repo made from the TT IHP template. This triggers the free GDS Action. Then check
   `docs/GITHUB_ACTION.md`: GDS, precheck, DRC/LVS, 48 MHz STA and gl_test must all be green.
4. Optional: the Jane Street interest sign-up form. Non-binding, but it is a sign-up.
5. Final Jane Street submission form when it is published (before 18 Jan 2027).
6. No payment is needed. Jane Street funds the winners' tapeout. A self-funded TT shuttle would be about €1,680 for 24 tiles and is **not** planned.
