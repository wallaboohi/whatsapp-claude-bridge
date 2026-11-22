#!/usr/bin/env python3
import sys
sys.path.insert(0, 'agent')
import progress_bars as pb

bars_to_test = ['cascade', 'stripes', 'gradient_dark', 'circuit', 'pulse_glow', 'vortex', 'matrix_rain', 'br_gradient']

print('🎨 ברים חדשים ומגניבים:')
print('=' * 60)
for bar_id in bars_to_test:
    pcts = [0, 25, 50, 75, 100]
    examples = ' → '.join(f'{p}%: {pb.render(bar_id, p, 10)}' for p in pcts)
    print(f'\n{bar_id:20} {examples}')
print('\n' + '=' * 60)
print('✅ הברים החדשים מוכנים לשימוש!')
