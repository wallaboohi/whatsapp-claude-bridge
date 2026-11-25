import re
from pathlib import Path
from collections import Counter
raw = Path(r'research/eod-course/notes/annex-b-raw.txt').read_text(encoding='utf-8')
nums = re.findall(r'(?m)^(\d+\.\d+\.\d+\.\d+)\s*$', raw)
print('total', len(nums))
by_level = Counter()
for n in nums:
    suf = n.split('.')[-1]
    by_level[{'1':'1','2':'2','3':'3','4':'3+'}.get(suf,suf)] += 1
print('by_level', dict(sorted(by_level.items())))
tests = re.findall(r'\d+(?:\.\d+)?\s*/\s*(Timed Written Exam|Visual/Oral|Focused skill test|Assessed live task)', raw, re.I)
print('test_types', dict(Counter(t.title().replace('Written Exam','Written Exam') for t in tests)))
hours = re.findall(r'(\d+(?:\.\d+)?)\s*/\s*(?:Timed Written Exam|Visual/Oral|Focused skill test|Assessed live task)', raw, re.I)
print('hours_sum', sum(float(h) for h in hours), 'count', len(hours))
cats = ["Theory & Knowledge","Equipment Skills","Practical EOD Skills","Management & Leadership","Deployment & Post Task","Reporting & Data","Storage & Transport","Advanced Explosive Theory 3+","Bulk Demolitions 3+","Aerial Bombs 3+","Guided Weapons 3+","Chemical Ordnance (Basic) 3+","AFV Clearance 3+"]
blocks = re.split(r'(?m)^(\d+\.\d+\.\d+\.\d+)\s*$', raw)
cat_count = Counter()
for i in range(1,len(blocks),2):
    b = blocks[i+1] if i+1 < len(blocks) else ''
    bn=' '.join(b.split())
    found='UNKNOWN'
    for c in cats:
        if c in bn:
            found=c; break
    if found=='UNKNOWN':
        # try split category names
        if 'Theory' in bn and 'Knowledge' in bn: found='Theory & Knowledge'
        elif 'Equipment' in bn and 'Skills' in bn: found='Equipment Skills'
        elif 'Practical EOD' in bn: found='Practical EOD Skills'
        elif 'Management' in bn and 'Leadership' in bn: found='Management & Leadership'
        elif 'Deployment' in bn and 'Post Task' in bn: found='Deployment & Post Task'
        elif 'Reporting' in bn and 'Data' in bn: found='Reporting & Data'
        elif 'Storage' in bn and 'Transport' in bn: found='Storage & Transport'
    cat_count[found]+=1
print('cats', dict(cat_count.most_common()))
