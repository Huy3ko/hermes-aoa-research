#!/usr/bin/env python3
"""Shared helpers: one isolated lab run with its own capture proxy + aggregation."""
import hashlib, json, os, re, shutil, socket, sqlite3, subprocess, sys, time
from pathlib import Path

LAB = Path('<AOA_LAB_ROOT>')
PROFILE = Path('<AOA_LAB_ROOT>/profile-home')
ROUTER_LIVE = PROFILE / 'skills/cognitive/skill-router/SKILL.md'
ROUTER_A = LAB / 'variants/A/skill-router.SKILL.md'
ROUTER_COMPACT = LAB / 'variants/router_compact/SKILL.md'
PORT = 8765


def sha(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def reset_fixtures():
    import shutil as _sh
    src = LAB / 'variants/fixtures-pristine'
    dst = LAB / 'fixtures'
    if not src.is_dir():
        return
    if dst.exists():
        _sh.rmtree(dst)
    _sh.copytree(src, dst)
    # keep the fixture skill in the profile in sync
    fs = dst / 'skill/yantrikdb-fixture-backup/SKILL.md'
    pskill = PROFILE / 'skills/yantrikdb-fixture-backup/SKILL.md'
    pskill.parent.mkdir(parents=True, exist_ok=True)
    pskill.write_bytes(fs.read_bytes())


def apply_variant(variant: str):
    variant = variant.upper()
    if variant in ('A', 'B', 'C', 'D'):
        src = ROUTER_A if variant == 'A' else ROUTER_COMPACT
        ROUTER_LIVE.parent.mkdir(parents=True, exist_ok=True)
        ROUTER_LIVE.write_bytes(src.read_bytes())
        os.chmod(ROUTER_LIVE, 0o600)
    cfg_state = {}
    import variant_config
    cfg_state = variant_config.apply_config(variant)
    return {'variant': variant, 'router_sha256': sha(ROUTER_LIVE), 'router_bytes': ROUTER_LIVE.stat().st_size,
            'hide_skill_index': variant in ('C', 'D'), 'capability_lease': variant == 'D', **cfg_state}


def _port_open():
    try:
        with socket.create_connection(('127.0.0.1', PORT), timeout=0.5):
            return True
    except OSError:
        return False


def start_proxy(run_id: str, capture_root: Path):
    if _port_open():
        raise RuntimeError(f'port {PORT} already in use')
    env = os.environ.copy()
    env['LAB_RUN_ID'] = run_id
    env['LAB_PROXY_CAPTURE'] = str(capture_root)
    log = capture_root / '_proxy.log'
    capture_root.mkdir(parents=True, exist_ok=True)
    p = subprocess.Popen([sys.executable, str(LAB / 'scripts/capture_proxy.py')],
                         env=env, stdout=open(log, 'ab'), stderr=subprocess.STDOUT)
    for _ in range(100):
        if _port_open():
            return p
        if p.poll() is not None:
            raise RuntimeError('proxy exited early: ' + log.read_text()[-500:])
        time.sleep(0.05)
    p.terminate()
    raise RuntimeError('proxy did not open port')


def _stop_proxy(p):
    p.terminate()
    try:
        p.wait(timeout=5)
    except Exception:
        p.kill()


def _stop_proc(p, timeout=5):
    try:
        p.terminate()
        p.wait(timeout=timeout)
    except Exception:
        try:
            p.kill()
        except Exception:
            pass


def _start_host_bridge(sock_path: Path):
    """Host-side socat: UNIX-LISTEN -> capture proxy TCP 127.0.0.1:8765.

    The sandbox runs in its own network namespace (PrivateNetwork=yes), so it
    reaches the proxy only through this explicitly exposed Unix socket.
    """
    try:
        sock_path.unlink(missing_ok=True)
    except Exception:
        pass
    sock_path.parent.mkdir(parents=True, exist_ok=True)
    p = subprocess.Popen(
        ['socat', f'UNIX-LISTEN:{sock_path},fork,reuseaddr,mode=600', 'TCP4:127.0.0.1:8765'],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    for _ in range(100):
        if sock_path.exists():
            return p
        if p.poll() is not None:
            raise RuntimeError('host bridge socat exited early')
        time.sleep(0.03)
    _stop_proc(p)
    raise RuntimeError('host bridge socket did not appear')


def _new_session_tools(before_ids=()):
    """Tool usage in the newest session created since snapshot restore."""
    db = PROFILE / 'state.db'
    c = sqlite3.connect(f'file:{db}?mode=ro', uri=True)
    if before_ids:
        q = "select id from sessions where id not in (%s) order by started_at desc limit 1" % ','.join('?' * len(before_ids))
        row = c.execute(q, tuple(before_ids)).fetchone()
    else:
        row = c.execute("select id from sessions order by started_at desc limit 1").fetchone()
    if not row:
        c.close(); return {}, None
    sid = row[0]
    rows = c.execute("select role, tool_name from messages where session_id=?", (sid,)).fetchall()
    counts = {}
    for role, name in rows:
        if role == 'tool':
            counts[name or '?'] = counts.get(name or '?', 0) + 1
    # tool_calls in assistant messages too
    c.close()
    return counts, sid


def aggregate_capture(capture_dir: Path):
    metas = []
    for f in sorted(capture_dir.glob('meta-*.json')):
        try:
            metas.append(json.loads(f.read_text()))
        except Exception:
            pass
    chat = [m for m in metas if (m.get('usage') or {}).get('prompt_tokens')]
    def _role(m):
        return m.get('agent_role') or 'unknown'
    def _stats(role):
        rows = [m for m in chat if _role(m) == role]
        u = lambda key: sum(((m.get('usage') or {}).get(key) or 0) for m in rows)
        d = lambda key: sum((((m.get('usage') or {}).get('prompt_tokens_details') or {}).get(key) or 0) for m in rows)
        c = sum((((m.get('usage') or {}).get('opencode') or {}).get('list_cost') or 0.0) for m in rows)
        r = sum((((m.get('usage') or {}).get('completion_tokens_details') or {}).get('reasoning_tokens') or 0) for m in rows)
        return {'model_calls': len(rows), 'prompt_tokens': u('prompt_tokens'),
                'cached_tokens': d('cached_tokens'), 'list_cost_usd': round(c, 8),
                'reasoning_tokens': r, 'completion_tokens': u('completion_tokens')}
    parent_stats = _stats('parent')
    child_stats = _stats('child')
    unknown_stats = _stats('unknown')
    role_counts = {}
    for m in metas:
        r = _role(m)
        role_counts[r] = role_counts.get(r, 0) + 1
    def sum_u(key):
        return sum(((m.get('usage') or {}).get(key) or 0) for m in chat)
    def sum_detail(key):
        return sum((((m.get('usage') or {}).get('prompt_tokens_details') or {}).get(key) or 0) for m in chat)
    def sum_cost():
        return round(sum((((m.get('usage') or {}).get('opencode') or {}).get('list_cost') or 0.0) for m in chat), 8)
    first = chat[0] if chat else (metas[0] if metas else {})
    task_ttfct_ms = None
    cum_ms = 0.0
    for m in chat:
        if m.get('ttfct_ms') is not None:
            task_ttfct_ms = round(cum_ms + m['ttfct_ms'], 1)
            break
        cum_ms += (m.get('total_ms') or 0)
    summary = {
        'requests_total': len(metas),
        'model_calls': len(chat),
        'statuses': sorted({m.get('status') for m in metas}),
        'errors': [m.get('error') for m in metas if m.get('error')],
        'model': first.get('model'),
        'prompt_tokens': sum_u('prompt_tokens'),
        'cached_tokens': sum_detail('cached_tokens'),
        'completion_tokens': sum_u('completion_tokens'),
        'reasoning_tokens': sum((((m.get('usage') or {}).get('completion_tokens_details') or {}).get('reasoning_tokens') or 0) for m in chat),
        'list_cost_usd': sum_cost(),
        'ttfb_ms_first': first.get('ttfb_ms'),
        'ttfct_ms_first': first.get('ttfct_ms'),
        'task_ttfct_ms': task_ttfct_ms,
        'tt_reasoning_ms_first': first.get('tt_reasoning_ms'),
        'total_ms_first': first.get('total_ms'),
        'total_ms_all_calls': round(sum((m.get('total_ms') or 0) for m in chat), 1),
        'request_bytes_first': first.get('request_bytes'),
        'response_bytes_total': sum((m.get('response_bytes') or 0) for m in metas),
        'agent_role_counts': role_counts,
        'parent_model_calls': parent_stats['model_calls'],
        'parent_prompt_tokens': parent_stats['prompt_tokens'],
        'parent_cached_tokens': parent_stats['cached_tokens'],
        'parent_reasoning_tokens': parent_stats['reasoning_tokens'],
        'parent_completion_tokens': parent_stats['completion_tokens'],
        'parent_list_cost_usd': parent_stats['list_cost_usd'],
        'child_model_calls': child_stats['model_calls'],
        'child_prompt_tokens': child_stats['prompt_tokens'],
        'child_cached_tokens': child_stats['cached_tokens'],
        'child_reasoning_tokens': child_stats['reasoning_tokens'],
        'child_completion_tokens': child_stats['completion_tokens'],
        'child_list_cost_usd': child_stats['list_cost_usd'],
        'unknown_model_calls': unknown_stats['model_calls'],
        'unknown_prompt_tokens': unknown_stats['prompt_tokens'],
        'unknown_list_cost_usd': unknown_stats['list_cost_usd'],
    }
    return summary



def _lab_pids():
    out = set()
    # gateway pid from the profile's own pid file (covers children whose cmdline lacks the path)
    gp = PROFILE / 'gateway.pid'
    if gp.exists():
        try:
            raw = gp.read_text().strip()
            try: out.add(int(json.loads(raw).get('pid')))
            except Exception: out.add(int(raw.split()[0]))
        except Exception:
            pass
    for p in Path('/proc').iterdir():
        if not p.name.isdigit():
            continue
        try:
            stat = (p / 'stat').read_text().split(') ', 1)[1].split(' ')[0]
            if stat == 'Z':
                continue
            argv = (p / 'cmdline').read_bytes().decode('utf-8', 'replace').split('\0')
            joined = ' '.join(argv)
        except Exception:
            continue
        if 'hermes-adaptive-lab/runtime/venv/bin/python' in argv[0] or 'hermes-adaptive-lab/hermes-agent' in joined:
            out.add(int(p.name))
    return sorted(out)


def _stop_lab_processes(timeout=12.0):
    import signal
    pids = _lab_pids()
    if not pids:
        return
    for pid in pids:
        try: os.kill(pid, signal.SIGTERM)
        except Exception: pass
    end = time.time() + timeout
    while time.time() < end:
        if not _lab_pids():
            return
        time.sleep(0.2)
    for pid in _lab_pids():
        try: os.kill(pid, signal.SIGKILL)
        except Exception: pass
    for _ in range(20):
        if not _lab_pids():
            return
        time.sleep(0.2)


def run_one(run_id: str, prompt: str, variant: str, results_root: Path, timeout=600, record_tools=True, before_ids=(), cache_nonce: str = '', resume_sid: str | None = None, freeze_time: bool = False, context_selection: bool = False, selector_mode: str = 'lexical', memory_policy: str = 'off', delegation: bool = False, child_aoa: bool = False, max_spawn_depth: int = 1, config_override: str | None = None, extra_env: dict | None = None):
    capture_dir = results_root / run_id
    if capture_dir.exists():
        for old in list(capture_dir.glob('request-*.json')) + list(capture_dir.glob('meta-*.json')) + [capture_dir / 'summary.json']:
            if old.exists():
                old.unlink()
    capture_dir.mkdir(parents=True, exist_ok=True)
    os.chmod(capture_dir, 0o700)
    vin = apply_variant(variant)
    if config_override:
        src_cfg = LAB / 'variants' / config_override
        if src_cfg.exists():
            (PROFILE / 'config.yaml').write_bytes(src_cfg.read_bytes())
            vin['config_override'] = config_override
    if max_spawn_depth and int(max_spawn_depth) != 1:
        cp = PROFILE / 'config.yaml'
        ct = cp.read_text()
        anchor = '  oneshot_max_children: 8\n'
        if anchor in ct and 'max_spawn_depth:' not in ct:
            ct = ct.replace(anchor, anchor + f"  max_spawn_depth: {int(max_spawn_depth)}\n", 1)
            cp.write_text(ct)
    if freeze_time:
        cp = PROFILE / 'config.yaml'
        ct = cp.read_text()
        ct = ct.replace('  - hermes-time-awareness\n', '')
        cp.write_text(ct)
        vin['freeze_time'] = True
    reset_fixtures()
    proxy = start_proxy(run_id, results_root)
    bridge = None
    bridge_sock = LAB / 'work' / '.lab-proxy.sock'
    env = os.environ.copy()
    env['LAB_RUN_ID'] = run_id
    env['LAB_VARIANT'] = variant.upper()
    env['LAB_HIDE_SKILL_INDEX'] = '1' if variant.upper() in ('C', 'D') else '0'
    env['LAB_CAPABILITY_LEASE'] = '1' if variant.upper() == 'D' else '0'
    env['LAB_CONTEXT_SELECTION'] = '1' if context_selection else '0'
    env['LAB_CONTEXT_SELECTOR_MODE'] = selector_mode
    env['LAB_MEMORY_POLICY'] = '1' if memory_policy in ('on','probe','adaptive') else '0'
    env['LAB_MEMORY_POLICY_MODE'] = 'adaptive' if memory_policy == 'adaptive' else ('probe' if memory_policy == 'probe' else 'gate')
    env['LAB_DELEGATION'] = '1' if delegation else '0'
    env['LAB_CHILD_AOA'] = '1' if child_aoa else '0'
    env['LAB_CHILD_MINIMAL_CONTEXT'] = '1' if child_aoa else '0'
    env['LAB_CACHE_NONCE'] = cache_nonce or ''
    for _k, _v in (extra_env or {}).items():
        env[str(_k)] = str(_v)
    t0 = time.time()
    timed_out = False
    pre_args = ['--resume', resume_sid] if resume_sid else []
    lab_cmd = [str(LAB / 'scripts/hermes-lab')] + pre_args + ['-z', prompt]
    if os.environ.get('LAB_SANDBOX', '1') != '0':
        bridge = _start_host_bridge(bridge_sock)
        rw = f"{PROFILE} {LAB / 'work'} {LAB / 'user-home'}"
        inaccessible = ' '.join([
            '<LAB_HOME>',
            '<LAB_HOME>',
            '<LAB_HOME>',
            '<LAB_HOME>',
            '<PRIVATE_VAULT>',
            '<SHARED_DIR>',
            '<INTERNAL_PATH>',
        ])
        lab_cmd = [
            'systemd-run', '--user', '--quiet', '--wait', '--pipe', '--collect',
            '-p', 'ProtectSystem=strict', '-p', 'ProtectHome=read-only',
            '-p', 'NoNewPrivileges=yes', '-p', 'PrivateDevices=yes',
            '-p', 'PrivateNetwork=yes', '-p', 'ProtectHostname=yes',
            '-p', 'ProtectKernelTunables=yes', '-p', 'ProtectKernelModules=yes',
            '-p', 'ProtectKernelLogs=yes', '-p', 'RestrictRealtime=yes',
            '-p', 'LockPersonality=yes', '-p', 'UMask=0077',
            '-p', f'InaccessiblePaths={inaccessible}',
            '-p', f'ReadWritePaths={rw}', '-p', f'WorkingDirectory={LAB / "work"}',
            '--setenv', f'LAB_RUN_ID={run_id}',
            '--setenv', f'LAB_VARIANT={variant.upper()}',
            '--setenv', 'LAB_HIDE_SKILL_INDEX=' + ('1' if variant.upper() in ('C', 'D') else '0'),
            '--setenv', 'LAB_CAPABILITY_LEASE=' + ('1' if variant.upper() == 'D' else '0'),
            '--setenv', 'LAB_CONTEXT_SELECTION=' + ('1' if context_selection else '0'),
            '--setenv', 'LAB_CONTEXT_SELECTOR_MODE=' + selector_mode,
            '--setenv', 'LAB_MEMORY_POLICY=' + ('1' if memory_policy in ('on','probe','adaptive') else '0'),
            '--setenv', 'LAB_MEMORY_POLICY_MODE=' + ('adaptive' if memory_policy == 'adaptive' else ('probe' if memory_policy == 'probe' else 'gate')),
            '--setenv', 'LAB_DELEGATION=' + ('1' if delegation else '0'),
            '--setenv', 'LAB_CHILD_AOA=' + ('1' if child_aoa else '0'),
            '--setenv', 'LAB_CHILD_MINIMAL_CONTEXT=' + ('1' if child_aoa else '0'),
            '--setenv', f'LAB_CACHE_NONCE={cache_nonce or ""}',
            '--setenv', f'HERMES_HOME={PROFILE}',
            *(x for _k, _v in (extra_env or {}).items() for x in ('--setenv', f'{_k}={_v}')),
            sys.executable, str(LAB / 'scripts/in_sandbox_bridge.py'), str(bridge_sock),
            str(LAB / 'scripts/hermes-lab'), *pre_args, '-z', prompt,
        ]
    try:
        r = subprocess.run(lab_cmd, capture_output=True, text=True,
                           timeout=timeout, env=env)
        rc, stdout, stderr = r.returncode, r.stdout or '', r.stderr or ''
    except subprocess.TimeoutExpired as e:
        timed_out = True
        rc, stdout, stderr = 124, (e.stdout or b'').decode() if isinstance(e.stdout, bytes) else (e.stdout or ''), 'TIMEOUT'
    finally:
        _stop_proxy(proxy)
        if bridge is not None:
            _stop_proc(bridge)
        try:
            bridge_sock.unlink(missing_ok=True)
        except Exception:
            pass
    # stop every process of this standalone profile loudly (zombies count as dead)
    _stop_lab_processes()
    ev = PROFILE / 'plugin-data' / 'lab-capability-lease' / 'events.jsonl'
    if ev.exists() and ev.stat().st_size > 0:
        try:
            dst = capture_dir / 'lease-events.jsonl'
            dst.write_bytes(ev.read_bytes()); os.chmod(dst, 0o600)
        except Exception:
            pass
    wall = round(time.time() - t0, 2)
    for name, data in (('prompt.txt', prompt), ('stdout.txt', stdout), ('stderr.txt', stderr)):
        p = capture_dir / name
        fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        os.write(fd, data.encode()); os.close(fd)
    tools, sid = _new_session_tools(before_ids) if record_tools else ({}, None)
    agg = aggregate_capture(capture_dir)
    summary = {'run_id': run_id, 'variant': variant.upper(), 'cache_nonce': cache_nonce or '', 'sandbox': os.environ.get('LAB_SANDBOX', '1') != '0', 'rc': rc, 'timeout': timed_out, 'wall_s': wall,
               'session_id': sid, 'tool_counts': tools, 'success_proc': (rc == 0 and bool(stdout.strip()) and not timed_out),
               'variant_state': vin, **agg}
    p = capture_dir / 'summary.json'
    fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    os.write(fd, json.dumps(summary, indent=2, ensure_ascii=False).encode()); os.close(fd)
    return summary
