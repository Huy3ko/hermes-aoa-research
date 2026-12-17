from pathlib import Path
LAB = Path('<AOA_LAB_ROOT>')
for rel in ['variants/lab_memory_policy.py', 'profile-home/plugins/yantrikdb/yantrikdb/lab_memory_policy.py']:
    p = LAB / rel; t = p.read_text()
    t = t.replace('_DEEP_RE = re.compile(r"(?i)(alle\\s+erinnerungen|tief|gr[üu]ndlich|deep\\s+recall|all\\s+memories)")',
                  '_DEEP_RE = re.compile(r"(?i)(alle\\s+erinnerungen|tief|gr[üu]ndlich|deep\\s+recall|all\\s+memories)")\n_UNCERTAIN_RE = re.compile(r"(?i)(FIX-\\d+|hinterleg\\w*|laut\\s+|notiert|gespeichert|fr[üu]her\\w*|vorhin|stored|earlier)")')
    t = t.replace('''def policy_prefetch(query: str, *, session_id: str = "", recall_fn, state_dir: Path, deep_fn=None, probe_fn=None, probe_threshold: float = 0.1):''',
                  '''def decide_adaptive(query: str):
    """Adaptive combination: release/correction direct; strong need direct; uncertain probe; deep explicit; else dormant/working."""
    q = query or ""
    if _CORRECTION_RE.search(q):
        return "direct"
    if _COMPLETE_RE.search(q):
        return "release"
    if _DEEP_RE.search(q):
        return "deep"
    if _TARGETED_RE.search(q):
        return "direct"
    if _UNCERTAIN_RE.search(q):
        return "probe"
    if _WORKING_RE.search(q):
        return "working"
    return "dormant"


def policy_prefetch(query: str, *, session_id: str = "", recall_fn, state_dir: Path, deep_fn=None, probe_fn=None, probe_threshold: float = 0.1, mode: str = "gate"):''')
    t = t.replace('''    t0 = time.perf_counter()
    action = decide(query)
    q = query or ""
    block = ""
    probe_score = None
    probe_block = ""
    if probe_fn is not None and action not in ("release", "deep") and not _CORRECTION_RE.search(q):''',
                  '''    t0 = time.perf_counter()
    q = query or ""
    action = decide_adaptive(q) if mode == "adaptive" else decide(q)
    if mode == "adaptive" and action == "direct":
        action = "targeted"
    block = ""
    probe_score = None
    probe_block = ""
    use_probe = probe_fn is not None and action not in ("release", "deep", "working") and not _CORRECTION_RE.search(q) and (mode == "probe" or (mode == "adaptive" and action == "probe"))
    if mode == "adaptive" and action == "probe" and probe_fn is None:
        action = "targeted"
    if use_probe:''')
    t = t.replace('''                if raw:
                    block = raw
                    rec["block"] = block
                    rec["hash"] = hashlib.sha256(block.encode()).hexdigest()[:16]
                    rec["updated"] = time.time()
                    outcome = "targeted_recall" if action == "targeted" else "deep_recall"
                else:
                    rec["block"] = ""
                    outcome = "empty" if action != "deep" else "empty_deep"''',
                  '''                if not raw and mode == "adaptive" and deep_fn is not None and action == "targeted":
                    try:
                        raw = deep_fn(q)
                    except Exception:
                        raw = ""
                    if raw:
                        action = "deep"
                if raw:
                    block = raw
                    rec["block"] = block
                    rec["hash"] = hashlib.sha256(block.encode()).hexdigest()[:16]
                    rec["updated"] = time.time()
                    outcome = "targeted_recall" if action == "targeted" else "deep_recall"
                else:
                    rec["block"] = ""
                    outcome = "empty" if action != "deep" else "empty_deep"''')
    p.write_text(t)
# YantrikDB adapter: pass mode and probe_fn in adaptive too
p = LAB / 'profile-home/plugins/yantrikdb/yantrikdb/__init__.py'; t = p.read_text()
t = t.replace('''                if os.environ.get("LAB_MEMORY_POLICY_MODE") == "probe":''', '''                if os.environ.get("LAB_MEMORY_POLICY_MODE") in ("probe", "adaptive"):''')
t = t.replace('''                                       probe_fn=probe_fn,
                                       probe_threshold=float(os.environ.get("LAB_MEMORY_PROBE_THRESHOLD", "0.1")))''',
                  '''                                       probe_fn=probe_fn,
                                       probe_threshold=float(os.environ.get("LAB_MEMORY_PROBE_THRESHOLD", "0.1")),
                                       mode=os.environ.get("LAB_MEMORY_POLICY_MODE", "gate"))''')
p.write_text(t)
# lab_runner: accept adaptive
p = LAB / 'scripts/lab_runner.py'; t = p.read_text()
t = t.replace("env['LAB_MEMORY_POLICY'] = '1' if memory_policy in ('on','probe') else '0'", "env['LAB_MEMORY_POLICY'] = '1' if memory_policy in ('on','probe','adaptive') else '0'")
t = t.replace("env['LAB_MEMORY_POLICY_MODE'] = 'probe' if memory_policy == 'probe' else 'gate'", "env['LAB_MEMORY_POLICY_MODE'] = 'adaptive' if memory_policy == 'adaptive' else ('probe' if memory_policy == 'probe' else 'gate')")
t = t.replace("'--setenv', 'LAB_MEMORY_POLICY=' + ('1' if memory_policy in ('on','probe') else '0'),", "'--setenv', 'LAB_MEMORY_POLICY=' + ('1' if memory_policy in ('on','probe','adaptive') else '0'),")
t = t.replace("'--setenv', 'LAB_MEMORY_POLICY_MODE=' + ('probe' if memory_policy == 'probe' else 'gate'),", "'--setenv', 'LAB_MEMORY_POLICY_MODE=' + ('adaptive' if memory_policy == 'adaptive' else ('probe' if memory_policy == 'probe' else 'gate')),")
p.write_text(t)
print('adaptive mode patched')
