#!/usr/bin/env python3
"""False-negative decision-gate probe: query with no memory keyword, policy on."""
import json, sys
from pathlib import Path
LAB = Path('<AOA_LAB_ROOT>')
sys.path.insert(0, str(LAB / 'scripts'))
import profile_state, lab_runner, score as scorer

def main():
    root = LAB / 'results/phase4-fn-on'; root.mkdir(parents=True, exist_ok=True)
    tasks = json.loads((LAB / 'tasks/tasks_phase4_e4.json').read_text())
    rub = json.loads((LAB / 'tasks/rubric_phase4_e4.json').read_text())
    task = 'memory_false_negative'
    profile_state.restore('phase4-common')
    s = lab_runner.run_one('phase4-fn-on', tasks[task], 'D', root, timeout=300, before_ids=(), cache_nonce='p4-fn-on', memory_policy='on', context_selection=False)
    text = (root / 'phase4-fn-on' / 'stdout.txt').read_text() if (root / 'phase4-fn-on' / 'stdout.txt').exists() else ''
    sc = scorer.score_stdout(text, rub[task], s.get('tool_counts'))
    ev = LAB / 'profile-home/plugin-data/lab-memory-policy/events.jsonl'
    events = ev.read_text() if ev.exists() else ''
    rec = {**{k: s.get(k) for k in ('rc','quality','model_calls','prompt_tokens','cached_tokens','list_cost_usd','ttfb_ms_first','task_ttfct_ms','wall_s','tool_counts','session_id')},
           'quality': sc, 'policy_events': events[:1000], 'answer': text[:500]}
    (root / 'result.json').write_text(json.dumps(rec, indent=2, ensure_ascii=False))
    print(json.dumps(rec, indent=2, ensure_ascii=False))

if __name__ == '__main__':
    main()
