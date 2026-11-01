#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Direction 3 with a LOCAL open-source LLM as the property proposer.

AI proposes, formal verification checks. For each firmware program:
  1. prompt a locally run model (llama.cpp `llama-server`, bound to 127.0.0.1, no network, no API key)
     with the program source, its assembled listing and the harness signal vocabulary;
  2. parse the JSON it returns, validate every expression (identifier whitelist, operator whitelist,
     balanced parens, bit-index range) - invalid ones are counted and dropped;
  3. prove each valid property with the SAME harness as tools/pcprove.py (BMC depth 12, then k-induction k=4);
  3b. vacuity: a PROVED implication !(A)||B whose antecedent A is itself provably unreachable is VACUOUS (not accepted);
      a PROVED property that holds for ALL signal values (no design needed, e.g. c_x >= 0) is TAUTOLOGY (not accepted);
  4. optionally (--mutants) re-check the PROVED set against pcprove's program mutants.
Nothing leaves the box: the only network socket is the loopback llama-server.
Results: formal/pc_llm/<model-tag>/<prog>/report.json (+ raw prompt/response for reproducibility).

usage: pcasm_llm_propose.py PROG [PROG...] [--model GGUF] [--samples N] [--mutants] [--mut-cap N]
                            [--temp T] [--port P] [--max-props N] [--threads N] [--tag SUFFIX]"""
import json, os, re, subprocess, sys, time, urllib.request
from pathlib import Path
sys.path.insert(0, os.path.dirname(__file__))
import pcprove
from peasm import assemble

R = pcprove.R
LLM = Path(os.environ.get('LLM_DIR', '/home/box/llm'))
SERVER = next(LLM.glob('llama-*/llama-server'), None) or next(LLM.glob('llama-*/*/llama-server'), None)

SIGNALS = '''Signals you may use (Verilog, all sampled every cycle while out of reset):
  c_pc[5:0]      program counter (instruction index currently executing)
  c_dly[3:0]     remaining delay ticks of the current instruction's [n] suffix
  c_out[7:0]     pin output levels (c_out[k] = level driven on pin k when enabled)
  c_oe[7:0]      pin output enables (1 = pin k is driven by the core)
  c_x[7:0] c_y[7:0]  scratch registers X and Y
  c_lb           last sampled pin level (result of wait/tst/in on a pin)
  c_halted       core executed HALT
  viol_valid     a protocol violation has been latched (EXPECT/WITHIN/VIOL fired)
  viol_code[5:0] latched violation code;  viol_pc[5:0] PC of the instruction that raised it
  viol_cnt[7:0]  number of violations;    fz_cnt[15:0] number of injected faults (FUZZ)
  txe txf        host->core TX FIFO empty/full;  rxe rxf  core->host RX FIFO empty/full
Allowed operators: ! ~ && || == != < <= > >= & | ^ + - ( ) [k] and decimal constants. Use "!(A) || B" for "A implies B".
No $functions, no past values, no temporal operators: each property is a single-cycle combinational invariant.'''

PROMPT = '''You are a hardware verification engineer. Below is firmware for a small protocol engine core
("pe_core": one instruction per tick, optional [n] delay suffix, 8 pins, X/Y counters).
Propose up to {maxp} SAFETY INVARIANTS that should hold in EVERY reachable state of this program.
They will be checked by a formal prover (SymbiYosys k-induction); false ones will be rejected, so be specific
and useful: relate the PC to pin levels / output enables / counter ranges / violation codes, bound counters,
say which pins are never driven, which codes can be latched, etc. Prefer properties that would catch
bugs like a wrong jump target, a wrong loop constant, a wrong delay, a wrong pin or a wrong violation code.

{signals}

Firmware source ({name}.pe):
```
{src}
```
Assembled listing (pc: source line). The program has exactly {n} instructions, so c_pc is always 0..{last};
never write a property about a pc >= {n}. Pin names: {pins}.
{listing}

Rules: at most {maxp} properties, each about something DIFFERENT (do not enumerate the same template over many pcs);
use only pins the program actually touches unless you are claiming a pin is never driven; remember the [n] delay means
an instruction occupies its pc for n+1 ticks, and a `set pin` takes effect at the end of its instruction.

Answer with ONLY a JSON array, no prose, like:
[{{"id": "short_snake_name", "expr": "!(c_pc == 3) || c_out[0] == 1", "why": "one sentence"}}, ...]'''

IDENT = set('c_pc c_dly c_out c_oe c_x c_y c_lb c_halted viol_valid viol_code viol_pc viol_cnt fz_cnt txe txf rxe rxf'.split())
WIDTH = dict(c_pc=6, c_dly=4, c_out=8, c_oe=8, c_x=8, c_y=8, viol_code=6, viol_pc=6, viol_cnt=8, fz_cnt=16)
TOK = re.compile(r"\s*(?:(\d+'[dhb][0-9a-fA-F_]+|\d+)|([A-Za-z_]\w*)|(&&|\|\||==|!=|<=|>=|[!~<>&|^+\-()\[\]]))")


def validate(expr):
    """Return None if expr is a legal single-cycle invariant over the harness signals, else a reason."""
    if not isinstance(expr, str) or not expr.strip():
        return 'empty'
    pos, depth, prev, toks = 0, 0, None, []
    while pos < len(expr):
        m = TOK.match(expr, pos)
        if not m or m.end() == pos:
            return f'bad token at {expr[pos:pos+8]!r}'
        num, ident, op = m.groups(); pos = m.end()
        if ident and ident not in IDENT:
            return f'unknown identifier {ident}'
        if op == '(': depth += 1
        if op == ')': depth -= 1
        if depth < 0: return 'unbalanced )'
        toks.append(m.group().strip())
    if depth: return 'unbalanced ('
    for i, t in enumerate(toks):           # bit-select range check
        if t == '[' and i >= 1:
            if i + 2 >= len(toks) or not toks[i + 1].isdigit() or toks[i + 2] != ']':
                return 'bit select must be [const]'
            if toks[i - 1] not in WIDTH or int(toks[i + 1]) >= WIDTH[toks[i - 1]]:
                return f'bit index out of range {toks[i-1]}[{toks[i+1]}]'
    return None


TAUT_SV = """module taut(input wire clk, input wire [5:0] c_pc, viol_code, viol_pc, input wire [3:0] c_dly,
  input wire [7:0] c_out, c_oe, c_x, c_y, viol_cnt, input wire [15:0] fz_cnt,
  input wire c_lb, c_halted, viol_valid, txe, txf, rxe, rxf);
  always @(*) assert ({expr});
endmodule
"""
TAUT_SBY = """[options]
mode prove
depth 1
[engines]
smtbmc yices
[script]
read_verilog -formal -sv t.sv
prep -top taut
[files]
t.sv
"""


def tautology(expr, d):
    """True if expr holds for ALL values of the signals, independent of the design (vacuously useless)."""
    d.mkdir(parents=True, exist_ok=True)
    (d / 't.sv').write_text(TAUT_SV.format(expr=expr)); (d / 't.sby').write_text(TAUT_SBY)
    r = subprocess.run([pcprove.SBY, '-f', 't.sby'], cwd=d, capture_output=True, text=True, timeout=300)
    return 'DONE (PASS' in r.stdout


def listing(src):
    lines = [l.split('#')[0].rstrip() for l in src.splitlines()]
    out, pc = [], 0
    for l in lines:
        s = l.strip()
        if not s or s.startswith('.'): continue
        body = re.sub(r'^\w+:\s*', '', s)
        if not body: continue
        out.append(f'  {pc}: {s}'); pc += 1
    return '\n'.join(out)


def start_server(model, port, threads):
    try:
        urllib.request.urlopen(f'http://127.0.0.1:{port}/health', timeout=2); return None
    except Exception:
        pass
    p = subprocess.Popen([str(SERVER), '-m', str(model), '--host', '127.0.0.1', '--port', str(port),
                          '-c', '8192', '-np', '1', '-t', str(threads), '-lm', 'none', '--no-webui'],
                         stdout=open('/tmp/llama-server.log', 'w'), stderr=subprocess.STDOUT)
    for _ in range(600):
        try:
            if json.load(urllib.request.urlopen(f'http://127.0.0.1:{port}/health', timeout=2)).get('status') == 'ok':
                return p
        except Exception:
            time.sleep(1)
    raise RuntimeError('llama-server did not come up; see /tmp/llama-server.log')


def ask(port, prompt, temp, seed):
    body = json.dumps(dict(messages=[dict(role='user', content=prompt)], temperature=temp, seed=seed,
                           max_tokens=1500, repeat_penalty=1.1, frequency_penalty=0.3)).encode()
    req = urllib.request.Request(f'http://127.0.0.1:{port}/v1/chat/completions', body, {'Content-Type': 'application/json'})
    t = time.time(); r = json.load(urllib.request.urlopen(req, timeout=1800))
    return r['choices'][0]['message']['content'], time.time() - t, r.get('usage', {})


def parse(text):
    m = re.search(r'\[.*\]', text, re.S)
    if not m: return [], 'no JSON array'
    try:
        arr = json.loads(m.group())
    except Exception as e:
        # salvage individual objects
        arr = []
        for o in re.findall(r'\{[^{}]*\}', m.group()):
            try: arr.append(json.loads(o))
            except Exception: pass
        if not arr: return [], f'JSON error {e}'
    return [a for a in arr if isinstance(a, dict)], None


def norm(e): return re.sub(r'\s+', '', str(e))


def main():
    a = sys.argv[1:]
    def opt(k, d, f=str):
        if k in a:
            i = a.index(k); v = f(a[i + 1]); del a[i:i + 2]; return v
        return d
    model = Path(opt('--model', str(LLM / 'qwen2.5-coder-3b-instruct-q4_k_m.gguf')))
    samples = opt('--samples', 1, int); temp = opt('--temp', 0.2, float); port = opt('--port', 8089, int)
    maxp = opt('--max-props', 20, int); mut_cap = opt('--mut-cap', 10**6, int)
    run_tag = opt('--tag', '', str)
    threads = opt('--threads', int(os.environ.get('LLM_THREADS', 4)), int)
    do_mut = '--mutants' in a; progs = [x for x in a if not x.startswith('--')]
    tag = model.stem + run_tag
    srv = start_server(model, port, threads)
    allsum = {}
    try:
        for name in progs:
            src = (R / 'firmware' / f'{name}.pe').read_text(); words = assemble(src)
            outd = R / 'formal' / 'pc_llm' / tag / name; outd.mkdir(parents=True, exist_ok=True)
            pins = ', '.join(f'{m[0]} = pin {m[1]}' for m in re.findall(r'^\.pin\s+(\w+)\s+(\d)', src, re.M)) or 'none declared'
            prompt = PROMPT.format(maxp=maxp, signals=SIGNALS, name=name, src=src.strip(), listing=listing(src),
                                   n=len(words), last=len(words) - 1, pins=pins)
            (outd / 'prompt.txt').write_text(prompt)
            raw, props, invalid, gen_s, dupes = [], [], [], 0.0, 0
            for s in range(samples):
                text, dt, usage = ask(port, prompt, temp, 1234 + s); gen_s += dt
                raw.append(dict(seed=1234 + s, secs=round(dt, 1), usage=usage, text=text))
                arr, err = parse(text)
                if err: invalid.append(dict(sample=s, error=err))
                for p in arr:
                    pid = re.sub(r'\W', '_', str(p.get('id', 'p')))[:40] or 'p'
                    e = str(p.get('expr', '')).strip()
                    why = validate(e)
                    rec = dict(id=f'L{len(props) + len(invalid)}_{pid}', expr=e, why=str(p.get('why', ''))[:200])
                    if why: invalid.append(dict(rec, error=why)); continue
                    if any(norm(q['expr']) == norm(e) for q in props): dupes += 1; continue   # dedupe
                    if len(props) < maxp * samples: props.append(rec)
                    else: invalid.append(dict(rec, error='over cap (dropped)'))
            (outd / 'raw_responses.json').write_text(json.dumps(raw, indent=1))
            nprop = sum(len(parse(r['text'])[0]) for r in raw)
            scripted = {norm(p['expr']) for p in pcprove.scripted_proposer(src, words)}
            t = time.time()
            res = pcprove.prove_all(name, src, words, props, pcprove.DEPTH, tag='_llm') if props else []
            prove_s = time.time() - t
            for r in res: r['in_scripted'] = norm(r['expr']) in scripted
            # vacuity: for a PROVED "!(A) || B", prove "!(A)"; if that is PROVED too, A is unreachable -> vacuous
            vac = []
            for r in res:
                m = re.match(r'^\s*!\s*\((.*?)\)\s*\|\|', r['expr'])
                if r['status'] == 'PROVED' and m and validate(m.group(1)) is None:
                    vac.append(dict(id=r['id'] + '__vac', expr=f'!({m.group(1)})', why='vacuity check', of=r['id']))
            vres = pcprove.prove_all(name, src, words, vac, pcprove.DEPTH, tag='_llm') if vac else []
            vacuous = {v['of'] for v in vres if v['status'] == 'PROVED'}
            for r in res:
                if r['id'] in vacuous: r['status'] = 'VACUOUS'
                elif r['status'] == 'PROVED' and tautology(r['expr'], R / 'formal' / 'pc' / (name + '_llm') / (r['id'] + '__taut')):
                    r['status'] = 'TAUTOLOGY'
            cnt = lambda st: sum(r['status'] == st for r in res)
            acc = [r for r in res if r['status'] == 'PROVED']
            rep = dict(program=name, proposer=f'local LLM {model.name} via llama.cpp (127.0.0.1, CPU)',
                       samples=samples, temperature=temp, gen_secs=round(gen_s, 1), prove_secs=round(prove_s, 1),
                       proposed=nprop, duplicates=dupes, valid=len(props), invalid=invalid, proved=cnt('PROVED'),
                       refuted=cnt('REFUTED'), vacuous=cnt('VACUOUS'), tautology=cnt('TAUTOLOGY'), bounded=cnt('BOUNDED'), inv_fail=cnt('INV-FAIL'), error=cnt('ERROR'),
                       novel_proved=[r['id'] for r in acc if not r['in_scripted']], results=res)
            print(name, f"proposed={nprop} dup={dupes} valid={len(props)} proved={rep['proved']} refuted={rep['refuted']} "
                  f"vacuous={rep['vacuous']} taut={rep['tautology']} bounded={rep['bounded']} err={rep['error']} gen={gen_s:.0f}s prove={prove_s:.0f}s", flush=True)
            if do_mut and acc:
                pcprove.REF[:] = [str(R / 'formal' / 'pc' / (name + '_llm') / 'prog_inv.vh')]
                mres = []; t = time.time()
                for mid, pc, w2, desc in pcprove.mutants(src)[:mut_cap]:
                    mw = list(words); mw[pc] = w2 & 0xFFFF
                    try:
                        rr = pcprove.prove_all(name, src, mw, [dict(r) for r in acc], pcprove.DEPTH, tag='_llmmut')
                    except AssertionError:
                        mres.append(dict(id=mid, desc=desc, killed=True, by=['fwinv:HALT/abstraction'])); continue
                    by = [r['id'] for r in rr if r['status'] in ('REFUTED', 'INV-FAIL')]
                    mres.append(dict(id=mid, desc=desc, killed=bool(by), by=by))
                    print('  ', mid, 'KILLED' if by else 'survived', by, flush=True)
                pcprove.REF.clear()
                rep['mutants'] = mres; rep['mut_secs'] = round(time.time() - t, 1)
                rep['mutants_killed'] = f"{sum(m['killed'] for m in mres)}/{len(mres)}"
                print('  mutants killed', rep['mutants_killed'], flush=True)
            (outd / 'report.json').write_text(json.dumps(rep, indent=1))
            allsum[name] = {k: rep[k] for k in ('proposed', 'duplicates', 'valid', 'proved', 'refuted', 'vacuous', 'tautology', 'bounded', 'error',
                                                 'gen_secs', 'prove_secs') } | {'mutants_killed': rep.get('mutants_killed')}
        (R / 'formal' / 'pc_llm' / tag / 'summary.json').write_text(json.dumps(allsum, indent=1))
    finally:
        if srv: srv.terminate()


if __name__ == '__main__':
    main()
