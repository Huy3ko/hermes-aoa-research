from pathlib import Path
LAB = Path('<AOA_LAB_ROOT>')
old = '''    probe_score = None
    if probe_fn is not None and action not in ("release", "deep") and not _CORRECTION_RE.search(q):
        try:
            probe_score = float(probe_fn(q) or 0.0)
        except Exception:
            probe_score = None
        if probe_score is None or probe_score < probe_threshold:
            action = "dormant"
        else:
            action = "targeted"'''
new = '''    probe_score = None
    probe_block = ""
    if probe_fn is not None and action not in ("release", "deep") and not _CORRECTION_RE.search(q):
        try:
            pr = probe_fn(q)
            if isinstance(pr, dict):
                probe_score = float(pr.get("score") or 0.0)
                probe_block = str(pr.get("block") or pr.get("text") or "")
            elif isinstance(pr, (tuple, list)) and len(pr) >= 2:
                probe_score = float(pr[0] or 0.0); probe_block = str(pr[1] or "")
            else:
                probe_score = float(pr or 0.0)
        except Exception:
            probe_score = None
        if probe_score is None or probe_score < probe_threshold:
            action = "dormant"
        elif probe_block:
            action = "probe_hit"
        else:
            action = "targeted"'''
for path in ['variants/lab_memory_policy.py', 'profile-home/plugins/yantrikdb/yantrikdb/lab_memory_policy.py']:
    p = LAB / path
    t = p.read_text()
    assert old in t, path
    t = t.replace(old, new)
    old2 = '''        else:  # targeted / deep: call provider; invalidate old cache first
            rec = {"last_action": action, "updated": time.time()}'''
    new2 = '''        elif action == "probe_hit":
            block = probe_block
            rec = {"last_action": "probe_hit", "block": block, "reuses": 0, "updated": time.time()}
            st[sid] = rec; _save(d, st)
            outcome = "probe_hit"
        else:  # targeted / deep: call provider; invalidate old cache first
            rec = {"last_action": action, "updated": time.time()}'''
    assert old2 in t, path + ' old2'
    t = t.replace(old2, new2)
    p.write_text(t)
p = LAB / 'profile-home/plugins/yantrikdb/yantrikdb/__init__.py'
t = p.read_text()
old3 = '''                    def _probe(q):
                        try:
                            res = self._recall_with_base_fallback(q, top_k=1)
                            return float((res[0] or {}).get("score") or 0.0) if res else 0.0
                        except Exception:
                            return 0.0
                    probe_fn = _probe'''
new3 = '''                    def _probe(q):
                        try:
                            res = self._recall_with_base_fallback(q, top_k=1)
                            if not res:
                                return {"score": 0.0, "text": ""}
                            top = res[0]
                            return {"score": float(top.get("score") or 0.0), "text": self._format_recall_block([top], limit=1)}
                        except Exception:
                            return {"score": 0.0, "text": ""}
                    probe_fn = _probe'''
assert old3 in t, 'probe old'
t = t.replace(old3, new3)
p.write_text(t)
print('patched probe reuse')
