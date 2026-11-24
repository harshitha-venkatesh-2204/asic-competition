#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Run the cocotb suite without make (equivalent to `make` in this directory).
GATES=yes PDK_ROOT=... runs gate-level sim on test/gate_level_netlist.v."""
import os
from pathlib import Path
from cocotb_tools.runner import get_runner

here = Path(__file__).resolve().parent
src = here.parent / 'src'
gl = os.environ.get('GATES') == 'yes'
if gl:
    pdkname = os.environ.get('PDK', 'ihp-sg13cmos5l')
    pdk = Path(os.environ['PDK_ROOT']) / pdkname / 'libs.ref'
    pre = pdkname.replace('ihp-', '')
    sources = [p for p in (pdk / f'{pre}_stdcell/verilog/{pre}_udp.v',) if p.exists()]
    sources += [pdk / f'{pre}_stdcell/verilog/{pre}_stdcell.v', here / 'gate_level_netlist.v']
    defines = {'GL_TEST': 1, 'FUNCTIONAL': 1, 'SIM': 1}
    if os.environ.get('POWER_PINS') == 'yes':   # post-PnR (pnl) netlist with VPWR/VGND ports
        defines['USE_POWER_PINS'] = 1
else:
    sources = [src / f for f in ('project.v', 'pe_core.v', 'pe_fifo.v', 'usb_phy.v', 'usb_dev.v')]
    defines = {}
if os.environ.get('VCD'):                     # VCD=path -> plain VCD dump (for tools/wave_png.py)
    defines['VCD'] = 1                        # tb.v dumps waves.vcd in the build dir; moved below
simname = os.environ.get('SIM', 'icarus')     # SIM=verilator RTL_COV=yes -> line/toggle coverage
cov = os.environ.get('RTL_COV') == 'yes'
bd = here / ('sim_build/gl' if gl else ('sim_build/vcd' if os.environ.get('VCD') else 'sim_build/rtl')) if simname == 'icarus' else here / 'sim_build/vl'
if os.environ.get('SIM_BUILD'):              # separate build dir: lets runs go in parallel
    bd = Path(os.environ['SIM_BUILD'])
r = get_runner(simname)
if os.environ.get('VCD') and simname == 'icarus':   # cocotb passes vvp '-none' when waves are off; ask for VCD instead
    _tc = r._test_command
    r._test_command = lambda: [[('-vcd' if a == '-none' else a) for a in c] for c in _tc()]
extra = {}
if simname == 'verilator':
    extra['build_args'] = ['--timing', '-Wno-fatal', '-Wno-lint', '-Wno-style'] + (
        ['--coverage-line', '--coverage-toggle', '--coverage-underscore'] if cov else [])
r.build(sources=sources + [here / 'tb.v'], hdl_toplevel='tb', includes=[src], defines=defines,
        build_dir=bd, always=True, timescale=('1ns', '1ps'), **extra)
r.test(hdl_toplevel='tb', test_module=os.environ.get('TESTMOD', 'test'), test_dir=here, build_dir=bd,
       results_xml=os.environ.get('RESULTS_XML', str(here / 'results.xml')))
if os.environ.get('VCD'):
    import shutil
    for c in (bd / 'waves.vcd', here / 'waves.vcd'):
        if c.exists():
            shutil.move(str(c), os.environ['VCD'])
