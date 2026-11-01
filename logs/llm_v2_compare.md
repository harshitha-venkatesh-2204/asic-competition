| proposer | proposed | valid | PROVED | refuted | bounded | vacuous+taut | mutants killed | LLM gen time |
|---|---|---|---|---|---|---|---|---|
| scripted (rule-based) - baseline | 129 | 129 | 125 | 0 | 4 | n/a | 31/137 = 23% | 0 s |
| scripted without `f_ref` (the whole-state-space certificate the LLM cannot name) | - | - | - | - | - | - | 22/137 = 16% | 0 s |
| LLM v1 7B (before) | 131 | 94 | 40 | 24 | 14 | 16 | 4/137 = 3% | 1732 s |
| LLM v2 7B: sample 0 only (grammar + few-shot, T=0.2) | 103 | 103 | 65 | 8 | 30 | 0 | 11/137 = 8% |  |
| LLM v2 7B: all samples, no repair | 305 | 243 | 128 | 35 | 78 | 2 | 16/137 = 12% |  |
| LLM v2 7B: all samples + cex repair (full v2) | 393 | 287 | 130 | 62 | 93 | 2 | 16/137 = 12% | 2145 s (whole run) |
| **hybrid: scripted ∪ LLM v2** | - | - | - | - | - | - | 32/137 = 23% |  |
| LLM v2 targeted (sees scripted cert + survivors): sample 0 only (grammar + few-shot, T=0.2) | 103 | 93 | 17 | 18 | 51 | 7 | 1/137 = 1% |  |
| LLM v2 targeted (sees scripted cert + survivors): all samples, no repair | 206 | 182 | 27 | 42 | 100 | 13 | 1/137 = 1% |  |
| LLM v2 targeted (sees scripted cert + survivors): all samples + cex repair (full v2) | 277 | 231 | 27 | 89 | 102 | 13 | 1/137 = 1% | 1567 s (whole run) |
| **hybrid: scripted ∪ LLM v2 ∪ targeted** | - | - | - | - | - | - | 32/137 = 23% |  |

Per program: mutants killed (scripted | v1 | v2 | targeted | hybrid) and mutants killed by the LLM that scripted misses
| program | mutants | scripted | v1 | v2 | targeted | hybrid | new kills (not in scripted) |
|---|---|---|---|---|---|---|---|
| uart_tx | 7 | 2 | 1 | 2 | 0 | 2 | - |
| uart_rx | 6 | 2 | 0 | 1 | 0 | 2 | - |
| chk_uart | 16 | 5 | 0 | 3 | 0 | 5 | - |
| i2c_master | 49 | 10 | 0 | 3 | 1 | 11 | pc11_jmp+1 |
| chk_i2c | 21 | 3 | 0 | 2 | 0 | 3 | - |
| spi_mode0 | 10 | 6 | 3 | 2 | 0 | 6 | - |
| chk_spi_mode0 | 28 | 3 | 0 | 3 | 0 | 3 | - |
