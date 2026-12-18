#!/usr/bin/env python3
"""Assemble page_full.tsx = page_head.tsx + data_block.ts + page_tail.tsx (the complete Page source)."""
OUT = '/workspace/combined-mi'
s = open(f'{OUT}/page_head.tsx').read() + open(f'{OUT}/data_block.ts').read() + open(f'{OUT}/page_tail.tsx').read()
open(f'{OUT}/page_full.tsx', 'w').write(s); print('page_full.tsx', len(s), 'bytes')
