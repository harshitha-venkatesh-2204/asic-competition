# Bigger program memory and a CRC-15 unit (13 December 2026, in progress)

Timeline, so nobody has to guess: engine 0's hardware was frozen on 2 November. The second engine was added on 13 December. On the evening of 13 December Harshitha asked for more of the spare area to be used ("Yes", 5:33 PM), and the AI assistant (Grok Bot) added the two blocks below. This branch is not merged and has not passed layout sign-off yet.

## 128 words per engine

Each engine's program memory is now 128 x 16 bits, organised as two 64-word pages. Nothing about a 64-word program changes:

* A program runs in the page it starts in. The program counter wraps from word 63 back to word 0 inside that page, exactly as the 64-word core did (the engine's golden-model test checks this and failed until the wrap was kept).
* `jmp` still carries a 6-bit address, which means "this page".
* A new instruction, `far P`, makes the next `jmp` go to page P instead. That is the only way between pages.
* The host loads page 1 by sending `0x11 1` first. `0x80|a` and `0x40|a` then reach words 64 + a. `0x11` resets to 0, so an old host that never sends it gets the old 64-word map.

Two uses: a program longer than 64 words, or two separate programs kept loaded and switched between with one `far`.

## CRC-15 for CAN

A 15-bit CRC register with the CAN polynomial (x^15 + x^14 + x^10 + x^8 + x^7 + x^4 + x^3 + 1, 0x4599). While enabled it takes every bit the engine shifts with `in` or `out`, so the firmware gets the CRC of exactly what it sent or sampled, with no extra instructions per bit. In destuff mode it skips the bit that follows five equal bits, which is a CAN stuff bit, so it can be fed the wire as it is.

| instruction | does |
|---|---|
| `crc clr on` / `crc on destuff` / `crc off` | clear, enable, pick destuff mode |
| `crc hi` / `crc lo` | copy the CRC's top 7 bits / low 8 bits into ISR, to `push` to the host |
| `crc zero` | LB = 1 if the CRC is 0, which is what a correct frame leaves after its own CRC field; `jmp lb` acts on it |

All of these use encodings of the old MISC `nop` slot that no program used, so existing binaries decode the same.

## What is checked (RTL simulation)

`test/test_imem_crc.py`, results in [`logs/imem_rtl_test_imem_crc.log`](../logs/imem_rtl_test_imem_crc.log):

* CRC of ASCII "123456789" equals the published CRC-15/CAN check value, 0x059E.
* Random bit strings match the software reference `can_crc15()`.
* Whole CAN frames from `can_frame()`, CRC field included, leave 0 (`crc zero` sets FLAG); the same frame with one flipped bit doesn't.
* A negative control (polynomial 0x4599 changed to 0x4598) fails the check-value test ([log](../logs/imem_negctl_poly.log)).
* Destuff mode: the bit-stuffed frame as it is on the wire checks to 0; without destuff it doesn't.
* A program in words 64..127, reached with `far 1`, runs a loop there and comes back with `far 0`.

Existing suites on this RTL: see `logs/imem_rtl_*.log`.

## What is not done

* The CAN firmware does not use the CRC unit yet, so the node still can't acknowledge other nodes' frames or send error frames. The known-limit line about CAN stays until a receiver that checks and ACKs frames is written and tested. The hardware piece it needs is now in place.
* The PS/2 per-bit inhibit fix is not written yet; it now has room (128 words).
* Layout, precheck and gate-level results for this version are pending; see `PLAN.md`.

## Update, 2026-12-13 evening

* The assembler now refuses a jmp whose label is on another 64-word page unless a far to that page comes right before it (tools/peasm.py). All 27 firmware files still assemble.
* test_imem_128_far_jump had a bug: the label it jumped back to was never defined, and it counted pin edges only after the run command returned, when the program had already finished. Fixed. It passes in simulation: logs/imem_far_jump.log.
* Negative control: with far ignored in the RTL (jtarget always stays on the current page), the same test fails, as it should: logs/imem_negctl_far.log.
* The RTL itself has not changed since the commit that is being hardened. Only the test and the assembler changed.
