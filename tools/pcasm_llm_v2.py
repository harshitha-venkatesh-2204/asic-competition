#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Direction 3, local-LLM proposer v2. AI proposes, formal checks. LOCAL ONLY (llama-server on 127.0.0.1).

What v1 (tools/pcasm_llm_propose.py) did not have:
  * GBNF grammar: the model can only emit a JSON array of {"id","expr"} whose expr uses the harness signals/operators;
  * a stronger prompt: an ISA cheat sheet, per-pc delay column, and few-shot examples PROVED on two HELD-OUT programs
    (uart_tx_8e1, chk_spi_mode1: not among the 7 measured programs; tools/llm/fewshot.json);
  * several samples (sample 0 at --temp0, others at --temp) + dedupe;
  * counterexample repair: REFUTED properties are sent back with the BMC trace (pc/dly/out/oe/x/y/lb/pins per cycle),
    BOUNDED ones with "induction failed", up to --rounds rounds;
  * --targeted: the model also sees the scripted certificate and the mutants it does NOT kill, and is asked only for
    extra properties aimed at those (a hybrid proposer - reported separately from LLM-only).
Every property records its origin (sample, round), and every mutant records which properties kill it, so
ablations (grammar only / +samples / +repair) are computed from one run by tools/llm_v2_compare.py.
Vacuity/tautology checks and the mutant harness are the same as v1 / pcprove.py.
Output: formal/pc_llm/<tag>/<prog>/{prompt.txt, raw_responses.json, report.json}; a program with a report is skipped (resume).
usage: pcasm_llm_v2.py PROG... --tag TAG [--model GGUF] [--samples 3] [--temp0 0.2] [--temp 0.7] [--rounds 2]
                       [--max-props 15] [--targeted] [--no-grammar] [--mutants] [--threads 8] [--repair-model GGUF]"""
import json, os, re, sys, time, urllib.request
from pathlib import Path
sys.path.insert(0, os.path.dirname(__file__))
import pcprove
import pcasm_llm_propose as v1
from peasm import assemble

R = pcprove.R
SIGS = sorted(v1.IDENT, key=len, reverse=True)

def grammar(maxn):
    sig = ' | '.join(f'"{s}"' for s in SIGS)
    return f'''root ::= "[" item ("," item){{0,{maxn - 1}}} ws "]"
item ::= ws "{{\\"id\\": \\"" [a-z0-9_]{{1,28}} "\\", \\"expr\\": \\"" expr "\\"}}"
expr ::= un (sp bop sp un){{0,14}}
un ::= ("!" | "~")? prim
prim ::= "(" expr ")" | sig ("[" bit "]")? | num
bit ::= [0-9] | "1" [0-5]
sig ::= {sig}
bop ::= "&&" | "||" | "==" | "!=" | "<=" | ">=" | "<" | ">" | "&" | "|" | "^" | "+" | "-"
num ::= [0-9] | [1-9] [0-9] | [1-9] [0-9] [0-9]
sp ::= " "?
ws ::= [ \\n]{{0,2}}
'''

ISA = '''ISA cheat sheet (one instruction per tick). Delay timing matters: when the instruction at pc K with suffix "[n]" executes,
  the core moves on to its successor (K+1, or the jump target) and loads c_dly = n there; it waits at the SUCCESSOR while
  c_dly counts n..1 and executes it when c_dly == 0. So c_dly at a pc is bounded by the largest [n] of the instructions that
  lead INTO that pc, and is 0 at a pc whose predecessors all have no delay.
  set pin P v / set oe P v : drive level / enable of pin P (visible from the NEXT pc on);  set x k / set y k : load counter
  out P [msb] : shift one data bit to pin P (level is data dependent);  in P / tst P : sample pin P into c_lb
  wait L P : stay at this pc until pin P == L (then c_lb == L);  pull / push : TX/RX FIFO (pull stalls while TX empty)
  jmp L : always;  jmp !x L : if x==0;  jmp x-- L : if x!=0 then x=x-1 and jump, else fall through (so the next pc sees x==0)
  jmp lb L : if c_lb==1 (fall through => c_lb==0);  jmp txe/txne L
  expect P L c / within ... c / viol c : checker opcodes, latch viol_valid with viol_code=c and viol_pc=this pc
  halt : stop (c_halted).  Pins not touched by set oe are never driven (c_oe bit 0).'''

PROMPT = '''You are a hardware verification engineer writing formal invariants for firmware of a tiny protocol engine.
Each invariant is a single-cycle Verilog boolean over these signals, checked in EVERY reachable state by k-induction:
{signals}

{isa}

Good invariants are SPECIFIC to this program and would break if the program had a bug such as a wrong jump target,
a loop constant off by one, a delay off by one, `set oe` on the wrong pin, or a wrong violation code. Useful shapes:
  "!(c_pc == K) || c_out[P] == V"   pin level known at pc K (after a `set pin`, idle level at `pull`/`wait`)
  "!(c_pc == K) || c_dly <= D"      delay bound at pc K, D = largest [n] of the instructions leading into K
  "!(c_pc == K) || c_dly == 0"      pc K is only entered from instructions without a delay
  "!(c_pc == K) || c_x == V"        counter value right after `set x V` or after a `jmp x--` falls through (x == 0)
  "!(c_pc >= K) || c_oe[P]"         pin P enabled once past its `set oe`;  "c_oe <= M" / "!c_oe[P]" pins never driven
  "!viol_valid || viol_code == A || viol_code == B"   only the codes the program raises; same for viol_pc
  "c_x <= MAX", "c_pc < N", "fz_cnt == 0", "!c_halted", "!viol_valid" where they apply.

### Worked example 1 (held-out program uart_tx_8e1)
{ex1}
### Worked example 2 (held-out program chk_spi_mode1)
{ex2}

### Your program: {name}.pe   ({n} instructions, so c_pc is 0..{last}; never mention a pc >= {n}). Pins: {pins}.
```
{src}
```
Listing (pc: [delay] instruction):
{listing}
{extra}
Write up to {maxp} DIFFERENT invariants for {name} as a JSON array [{{"id": "...", "expr": "..."}}, ...]. Output only JSON.'''

REPAIR = '''The formal prover checked some of your invariants for {name} and they FAILED. Repair each one so it is TRUE in every
reachable state but still as specific as possible (keep the same intent; narrow the pc condition, fix the value, or add a
condition). Never repeat a failed expression unchanged. If an invariant cannot be fixed, replace it with a different specific invariant. Program listing:
{listing}

Failures:
{fails}

Answer with ONLY a JSON array of repaired invariants [{{"id": "...", "expr": "..."}}, ...], at most {maxp}.'''

TARGET = '''
A rule-based proposer already PROVED these invariants for this program (do NOT repeat them):
{cert}
They miss these program bugs (mutants: pc and the faulty instruction). Propose invariants that HOLD on the real program
but would be FALSE if the bug were present. Think about what changes at that pc: a jump target +1 skips or enters an
instruction, a delay +1 makes c_dly reach a larger value at that pc, a constant +1 changes the counter value.
{surv}'''

def listing2(src, words):
    I = pcprove.decode(words); out = []
    for (line, ins) in zip(v1.listing(src).splitlines(), I):
        pc, txt = line.split(':', 1)
        out.append(f'  {pc.strip()}: [{ins["d"]}] {re.sub(r"#.*", "", txt).strip()}')
    return '\n'.join(out)

def example(name, props):
    src = (R / 'firmware' / f'{name}.pe').read_text(); w = assemble(src)
    return f'Listing:\n{listing2(src, w)}\nPROVED invariants:\n' + json.dumps(
        [dict(id=f'e{i}', expr=e) for i, e in enumerate(props)], indent=0)

def ask(port, prompt, temp, seed, gram, maxtok=1400):
    body = dict(messages=[dict(role='user', content=prompt)], temperature=temp, seed=seed, max_tokens=maxtok,
                cache_prompt=True, repeat_penalty=1.05)
    if gram: body['grammar'] = gram
    req = urllib.request.Request(f'http://127.0.0.1:{port}/v1/chat/completions', json.dumps(body).encode(),
                                 {'Content-Type': 'application/json'})
    t = time.time(); r = json.load(urllib.request.urlopen(req, timeout=3600))
    return r['choices'][0]['message']['content'], time.time() - t, r.get('usage', {})

def cex(pd, k=14):
    """Compact counterexample table from the BMC trace of a REFUTED property."""
    f = pd / 'p_bmc' / 'engine_0' / 'trace.vcd'
    if not f.exists(): return '(no trace)'
    want = ['rst_n', 'c_pc', 'c_dly', 'c_out', 'c_oe', 'c_x', 'c_y', 'c_lb', 'pins_in', 'viol_valid', 'viol_code']
    ids, val, rows, t = {}, {}, [], None
    for line in f.read_text().splitlines():
        p = line.split()
        if p[:1] == ['$var'] and p[4] in want and p[4] not in ids.values(): ids[p[3]] = p[4]
        elif line.startswith('#'):
            if t is not None: rows.append(dict(val))
            t = int(line[1:])
        elif line[:1] == 'b' and len(p) == 2 and p[1] in ids: val[ids[p[1]]] = int(p[0][1:].replace('x', '0'), 2)
        elif line[:1] in '01' and line[1:] in ids: val[ids[line[1:]]] = int(line[0])
    if t is not None: rows.append(dict(val))
    rows = rows[-k:]
    hdr = 'cycle ' + ' '.join(f'{w}' for w in want if w != 'viol_code')
    fmt = lambda r: ' '.join((f'{r.get(w, 0):08b}' if w in ('c_out', 'c_oe', 'pins_in') else str(r.get(w, 0))) for w in want if w != 'viol_code')
    return hdr + ' (out/oe/pins_in as bits 7..0)\n' + '\n'.join(f'{i} {fmt(r)}' for i, r in enumerate(rows)) + '  <- fails here'

def take(text, tagp, props, invalid, seen, maxtotal, sample, rnd, of=None):
    arr, err = v1.parse(text); n = 0
    if err: invalid.append(dict(sample=sample, round=rnd, error=err))
    for p in arr:
        n += 1
        e = str(p.get('expr', '')).strip()
        rec = dict(id=f'{tagp}{len(props) + len(invalid)}_' + (re.sub(r'\W', '_', str(p.get('id', 'p')))[:28] or 'p'),
                   expr=e, sample=sample, round=rnd)
        if of: rec['repair_of'] = of
        why = v1.validate(e)
        if why: invalid.append(dict(rec, error=why)); continue
        if v1.norm(e) in seen: rec['dup'] = True; invalid.append(dict(rec, error='duplicate')); continue
        if len(props) >= maxtotal: invalid.append(dict(rec, error='over cap')); continue
        seen.add(v1.norm(e)); props.append(rec)
    return n

def classify(name, src, words, props):
    res = pcprove.prove_all(name, src, words, props, pcprove.DEPTH, tag='_llmv2') if props else []
    vac = []
    for r in res:
        m = re.match(r'^\s*!\s*\((.*?)\)\s*\|\|', r['expr'])
        if r['status'] == 'PROVED' and m and v1.validate(m.group(1)) is None:
            vac.append(dict(id=r['id'] + '__vac', expr=f'!({m.group(1)})', of=r['id']))
    vres = pcprove.prove_all(name, src, words, vac, pcprove.DEPTH, tag='_llmv2') if vac else []
    vacuous = {v['of'] for v in vres if v['status'] == 'PROVED'}
    for r in res:
        if r['id'] in vacuous: r['status'] = 'VACUOUS'
        elif r['status'] == 'PROVED' and v1.tautology(r['expr'], R / 'formal' / 'pc' / (name + '_llmv2') / (r['id'] + '__taut')):
            r['status'] = 'TAUTOLOGY'
    return res

def mutate(name, src, words, acc):
    pcprove.REF[:] = [str(R / 'formal' / 'pc' / (name + '_llmv2') / 'prog_inv.vh')]
    pcprove.build_hex(words, R / 'formal' / 'pc' / (name + '_llmv2'))
    out = []
    for mid, pc, w2, desc in pcprove.mutants(src):
        mw = list(words); mw[pc] = w2 & 0xFFFF
        try:
            rr = pcprove.prove_all(name, src, mw, [dict(id=r['id'], expr=r['expr']) for r in acc], pcprove.DEPTH, tag='_llmv2mut')
        except AssertionError:
            out.append(dict(id=mid, desc=desc, killed=True, by=['fwinv:HALT/abstraction'])); continue
        by = [r['id'] for r in rr if r['status'] in ('REFUTED', 'INV-FAIL')]
        out.append(dict(id=mid, desc=desc, killed=bool(by), by=by))
        print('  ', mid, 'KILLED' if by else 'survived', by, flush=True)
    pcprove.REF.clear()
    return out

def main():
    a = sys.argv[1:]
    def opt(k, d, f=str):
        if k in a:
            i = a.index(k); v = f(a[i + 1]); del a[i:i + 2]; return v
        return d
    model = Path(opt('--model', str(v1.LLM / 'qwen2.5-coder-7b-instruct-q4_k_m.gguf')))
    tag = opt('--tag', 'v2'); samples = opt('--samples', 3, int); t0 = opt('--temp0', 0.2, float); temp = opt('--temp', 0.7, float)
    rounds = opt('--rounds', 2, int); maxp = opt('--max-props', 15, int); port = opt('--port', 8089, int)
    threads = opt('--threads', 8, int)
    flags = {x for x in a if x.startswith('--')}; progs = [x for x in a if not x.startswith('--')]
    gram = None if '--no-grammar' in flags else grammar(maxp)
    fs = json.load(open(R / 'tools' / 'llm' / 'fewshot.json'))
    ex1, ex2 = example('uart_tx_8e1', fs['uart_tx_8e1']), example('chk_spi_mode1', fs['chk_spi_mode1'])
    srv = v1.start_server(model, port, threads)
    try:
        for name in progs:
            outd = R / 'formal' / 'pc_llm' / tag / name; outd.mkdir(parents=True, exist_ok=True)
            if (outd / 'report.json').exists(): print(name, 'done, skipped'); continue
            src = (R / 'firmware' / f'{name}.pe').read_text(); words = assemble(src)
            lst = listing2(src, words)
            pins = ', '.join(f'{m[0]} = pin {m[1]}' for m in re.findall(r'^\.pin\s+(\w+)\s+(\d)', src, re.M)) or 'none declared'
            extra = ''
            if '--targeted' in flags:
                cert = json.load(open(R / 'formal' / 'pc' / name / 'certificate.json'))
                acc = [r['expr'] for r in cert['results'] if r['status'] == 'PROVED' and r['expr'] != 'f_ref']
                rows = lst.splitlines(); surv = []
                for m in cert['mutants']:
                    if m['killed']: continue
                    pc = int(m['id'][2:].split('_')[0])
                    surv.append(f'  {m["id"]}: {m["desc"]} at {rows[pc].strip()}')
                extra = TARGET.format(cert='\n'.join('  ' + e for e in acc), surv='\n'.join(surv))
            prompt = PROMPT.format(signals=v1.SIGNALS, isa=ISA, ex1=ex1, ex2=ex2, name=name, n=len(words), last=len(words) - 1,
                                   pins=pins, src=src.strip(), listing=lst, extra=extra, maxp=maxp)
            (outd / 'prompt.txt').write_text(prompt)
            raw, props, invalid, seen, gen, proposed = [], [], [], set(), 0.0, 0
            for s in range(samples):
                text, dt, u = ask(port, prompt, t0 if s == 0 else temp, 1234 + s, gram); gen += dt
                raw.append(dict(kind='sample', sample=s, secs=round(dt, 1), usage=u, text=text))
                proposed += take(text, 'L', props, invalid, seen, maxp * samples, s, 0)
                print(name, f'sample {s}: {dt:.0f}s valid so far {len(props)}', flush=True)
            t = time.time(); res = classify(name, src, words, props); prove = time.time() - t
            allres = list(res)
            for rnd in range(1, rounds + 1):
                fails = [r for r in allres if r['status'] in ('REFUTED', 'BOUNDED') and r.get('round', 0) == rnd - 1][:10]
                if not fails: break
                ftxt = []
                for r in fails:
                    pd = R / 'formal' / 'pc' / (name + '_llmv2') / r['id']
                    ftxt.append(f'- {r["expr"]}\n  ' + ('REFUTED, counterexample (last cycles):\n' + cex(pd) if r['status'] == 'REFUTED'
                                                     else 'BOUNDED: no counterexample in 12 cycles but induction failed (too weak / not inductive); make it more specific or add the pc condition.'))
                rp = REPAIR.format(name=name, listing=lst, fails='\n'.join(ftxt), maxp=len(fails) + 2)
                text, dt, u = ask(port, rp, t0, 99 + rnd, gram); gen += dt
                raw.append(dict(kind='repair', round=rnd, secs=round(dt, 1), usage=u, prompt=rp, text=text))
                new = []; before = len(props)
                proposed += take(text, f'R{rnd}_', props, invalid, seen, 10**6, None, rnd)
                new = props[before:]
                t = time.time(); nres = classify(name, src, words, new); prove += time.time() - t
                allres += nres
                print(name, f'repair {rnd}: {dt:.0f}s new={len(new)} proved={sum(r["status"]=="PROVED" for r in nres)}', flush=True)
            cnt = lambda st: sum(r['status'] == st for r in allres)
            acc = [r for r in allres if r['status'] == 'PROVED']
            scripted = {v1.norm(p['expr']) for p in pcprove.scripted_proposer(src, words)}
            for r in allres: r['in_scripted'] = v1.norm(r['expr']) in scripted
            rep = dict(program=name, proposer=f'local LLM v2 {model.name} (llama.cpp, 127.0.0.1)', tag=tag, flags=sorted(flags),
                       samples=samples, temp0=t0, temp=temp, rounds=rounds, grammar=bool(gram), gen_secs=round(gen, 1),
                       prove_secs=round(prove, 1), proposed=proposed, valid=len(props), invalid=invalid,
                       duplicates=sum(1 for i in invalid if i.get('error') == 'duplicate'),
                       proved=cnt('PROVED'), refuted=cnt('REFUTED'), bounded=cnt('BOUNDED'), vacuous=cnt('VACUOUS'),
                       tautology=cnt('TAUTOLOGY'), inv_fail=cnt('INV-FAIL'), error=cnt('ERROR'), results=allres)
            print(name, {k: rep[k] for k in ('proposed', 'valid', 'proved', 'refuted', 'bounded', 'vacuous', 'tautology', 'gen_secs')}, flush=True)
            if '--mutants' in flags and acc:
                t = time.time(); rep['mutants'] = mutate(name, src, words, acc); rep['mut_secs'] = round(time.time() - t, 1)
                rep['mutants_killed'] = f"{sum(m['killed'] for m in rep['mutants'])}/{len(rep['mutants'])}"
                print('  mutants killed', rep['mutants_killed'], flush=True)
            (outd / 'report.json').write_text(json.dumps(rep, indent=1))
    finally:
        if srv: srv.terminate()

if __name__ == '__main__':
    main()
