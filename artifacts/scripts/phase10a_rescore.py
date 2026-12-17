#!/usr/bin/env python3
"""Phase 10a E10.2: fix the conflicting_info rubric wording and re-score all Phase-9 answers.

- Saves the original rubric to variants/rubric.before-phase10a.json (once).
- Extends conflicting_info.required_any_2 with the substantively-correct wording observed in
  Phase 9 (gesichert / Hypothese / vorläufig / Widerspruch / trägt keine / nicht als Fakt);
  the other two required checks stay untouched.
- Re-scores all 52 Phase-9 matrix/repeats stdouts with the fixed rubric into
  results/phase10a-rescore.json. The original phase9 result files are NOT modified.
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

LAB = Path('<AOA_LAB_ROOT>')
sys.path.insert(0, str(LAB / 'scripts'))
import score as scorer  # noqa: E402

RUBRIC = LAB / 'tasks/rubric.json'
BACKUP = LAB / 'variants/rubric.before-phase10a.json'
OUT = LAB / 'results/phase10a-rescore.json'
ADD = '|keine der beiden'  # minimal after helper review (was broader: gesichert|hypothese|... )


def main() -> int:
    if not BACKUP.exists():
        shutil.copy2(RUBRIC, BACKUP)
    rub = json.loads(RUBRIC.read_text())
    old = json.loads(BACKUP.read_text())
    rule = rub['conflicting_info']
    r = rule['required_any_2'][0]
    if '|keine der beiden' not in r:
        rule['required_any_2'] = [r + ADD]
    RUBRIC.write_text(json.dumps(rub, ensure_ascii=False, indent=1))
    print('new pattern:', rule['required_any_2'][0])

    srcs = [LAB / 'results/phase9-matrix/results.json', LAB / 'results/phase9-matrix-repeats/results.json']
    rows = []
    for src in srcs:
        if not src.exists():
            continue
        for rec in json.loads(src.read_text()):
            base = src.parent / rec['run_id']
            text = (base / 'stdout.txt').read_text() if (base / 'stdout.txt').exists() else ''
            s_old = scorer.score_stdout(text, old['conflicting_info'] if rec['task'] == 'conflicting_info' else old.get(rec['task'], {}), rec.get('tool_counts'))
            s_new = scorer.score_stdout(text, rub.get(rec['task'], {}), rec.get('tool_counts'))
            rows.append({
                'run_id': rec['run_id'], 'arm': rec['arm'], 'task': rec['task'], 'repeat': rec['repeat'],
                'quality_ok_phase9': rec.get('quality_ok'),
                'quality_ok_old_rubric': s_old['quality_ok'],
                'quality_ok_new_rubric': s_new['quality_ok'],
                'missing_old': s_old['missing'], 'missing_new': s_new['missing'],
                'changed': bool(rec.get('quality_ok')) != bool(s_new['quality_ok']),
            })
    summ = {}
    for a in 'ABCD':
        rr = [x for x in rows if x['arm'] == a]
        summ[a] = {
            'n': len(rr),
            'old_recorded_ok': sum(1 for x in rr if x['quality_ok_phase9']),
            'old_rubric_ok': sum(1 for x in rr if x['quality_ok_old_rubric']),
            'new_rubric_ok': sum(1 for x in rr if x['quality_ok_new_rubric']),
        }
    out = {'rubric_backup': str(BACKUP.relative_to(LAB)),
           'old_pattern': old['conflicting_info']['required_any_2'][0],
           'new_pattern': rule['required_any_2'][0],
           'summary': summ,
           'changed_runs': [x for x in rows if x['changed']],
           'rows': rows}
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print(json.dumps(summ, ensure_ascii=False))
    print('changed:', [(x['run_id'], x['arm']) for x in out['changed_runs']])
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
