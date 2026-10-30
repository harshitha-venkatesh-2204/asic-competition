#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Assemble firmware/*.pe to formal/fw/<name>.hex (64 words, padded with HALT) and
formal/fw/<name>_labels.vh (`define FW_<LABEL> addr) for the firmware-level proofs."""
import glob, os, sys
sys.path.insert(0, os.path.dirname(__file__))
from peasm import assemble

root = os.path.join(os.path.dirname(__file__), '..')
out = os.path.join(root, 'formal', 'fw')
os.makedirs(out, exist_ok=True)
for f in sorted(glob.glob(os.path.join(root, 'firmware', '*.pe'))):
    name = os.path.basename(f)[:-3]
    labels = {}
    words = assemble(open(f).read(), labels_out=labels)
    words += [0xE000] * (64 - len(words))
    with open(os.path.join(out, name + '.hex'), 'w') as h:
        h.write('\n'.join(f'{w:04x}' for w in words) + '\n')
    with open(os.path.join(out, name + '_labels.vh'), 'w') as h:
        for k, v in labels.items():
            h.write(f'`define FW_{k.upper()} {v}\n')
