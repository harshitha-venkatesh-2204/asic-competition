# Deep certificate (depth 80)

See the "Deep certificate" section of [COMBINED_CERT.md](COMBINED_CERT.md) for the authoritative numbers.

Headline (2026-11-05):
- Depth 12 combined: **32/137** (LLM unique 0).
- Depth 80 + `cfg_edges`: **123/137** (LLM unique 0; 14 survivors).
- Depth 80 + llm_surv + hand post-set facts on those survivors: **126/137**, **LLM unique 1** (`i2c_master pc38_const+1`, EQUIV-BOUNDED internal-state).
- Both remaining DISTINGUISHABLE survivors (`chk_i2c pc7_const+1`, `chk_spi_mode0 pc3_const+1`) killed by hand facts. **0 DISTINGUISHABLE left.**
- 11 survivors remain, all EQUIV-BOUNDED or EQUIV-PROVED.

Update (2026-11-08, strict attribution): + mined post-set facts (`d80ps`) and BMC depth 100 (`d100`): **135/137** killed, 2 survivors (`chk_spi_mode0 pc35_jmp+1` EQUIV-BOUNDED, `uart_rx pc10_jmp+1` EQUIV-PROVED). **LLM unique = 0** (pc38 is also killed by a non-LLM postset fact; LLM facts rediscover 6 kills).

Reproduce:
```
python3 tools/deep_cert.py --depth 80 --jobs 6 --tag d80
python3 tools/llm_surv.py <prog>          # after d80/<prog>.json exists
python3 tools/deep_cert.py --tag d80ls --only-surv d80 --depth 80 --jobs 6
python3 tools/deep_report.py d80 d80ls
python3 tools/postset_mine.py; python3 tools/llm_surv.py --src llm_postset <prog>
python3 tools/deep_cert.py --tag d80ps --only-surv d80 --depth 80 --jobs 6
python3 tools/deep_cert.py --tag d100 --only-surv d80ps --depth 100 --jobs 6
python3 tools/deep_report.py d80 d80ps d100
```

## 2026-11-09
`chk_spi_mode0 pc35_jmp+1` reclassified EQUIV-PROVED (dead code, lockstep miter k-induction); both remaining survivors are now proved equivalent. Details in docs/COMBINED_CERT.md.
