| proposer | proposed | valid (syntax) | PROVED (accepted) | refuted (cex) | bounded (induction inconclusive) | vacuous | tautology | error/timeout | mutants killed | LLM gen time |
|---|---|---|---|---|---|---|---|---|---|---|
| scripted (rule-based) | 129 | 129 | 125 | 0 | 4 | n/a | n/a | 0 | 31/137 = 23% | 0 s |
| LLM qwen2.5-coder-7b-instruct-q4_k_m (7 progs) | 131 | 94 | 40 | 24 | 14 | 2 | 14 | 0 | 4/137 = 3% (union with scripted 31/137; 0 killed only by LLM) | 1732 s |
| LLM qwen2.5-coder-3b-instruct-q4_k_m (7 progs) | 137 | 54 | 9 | 38 | 5 | 0 | 2 | 0 | 1/137 = 1% (union with scripted 31/137; 0 killed only by LLM) | 719 s |
| LLM qwen2.5-coder-7b-instruct-q4_k_m_s3 (1 progs) | 56 | 39 | 11 | 25 | 2 | 0 | 1 | 0 | 0/7 = 0% (union with scripted 2/7; 0 killed only by LLM) | 1058 s |

Per program (PROVED/proposed, mutants killed):
| program | scripted | qwen2.5-coder-7b-instruct-q4_k_m | qwen2.5-coder-3b-instruct-q4_k_m | qwen2.5-coder-7b-instruct-q4_k_m_s3 |
|---|---|---|---|---|
| uart_tx | 16/17, 2/7 | 5/19, 1/7 | 5/20, 1/7 | 11/56, 0/7 |
| uart_rx | 17/17, 2/6 | 4/19, 0/6 | 1/19, 0/6 | - |
| chk_uart | 20/20, 5/16 | 2/18, 0/16 | 0/16, 0/0 (none accepted) | - |
| i2c_master | 15/17, 10/49 | 3/19, 0/49 | 3/19, 0/49 | - |
| chk_i2c | 21/21, 3/21 | 13/19, 0/21 | 0/27, 0/0 (none accepted) | - |
| spi_mode0 | 17/18, 6/10 | 9/19, 3/10 | 0/16, 0/0 (none accepted) | - |
| chk_spi_mode0 | 19/19, 3/28 | 4/18, 0/28 | 0/20, 0/0 (none accepted) | - |
