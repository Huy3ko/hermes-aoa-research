#!/usr/bin/env python3
"""Snapshot / restore the isolated lab profile's databases for identical starting states."""
import argparse, hashlib, json, os, shutil, sqlite3, subprocess, sys, time
from pathlib import Path

LAB = Path('<AOA_LAB_ROOT>')
PROFILE = Path('<AOA_LAB_ROOT>/profile-home')
SNAPS = LAB / 'snapshots'
DB_FILES = ['state.db', 'yantrikdb-memory.db', 'time-awareness.db', 'projects.db', 'lcm-x.db', 'memory-store.db']
SIMPLE_FILES = ['.skills_prompt_snapshot.json']
DIRS = ['sessions', 'plugin-data']


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def tree_manifest(root: Path):
    out = {}
    if root.is_dir():
        for p in sorted(root.rglob('*')):
            if p.is_file():
                out[str(p.relative_to(root))] = sha(p)
    elif root.is_file():
        out[root.name] = sha(root)
    return out


def sqlite_backup(src: Path, dst: Path):
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists():
        dst.unlink()
    c = sqlite3.connect(f'file:{src}?mode=ro', uri=True)
    d = sqlite3.connect(str(dst))
    with d:
        c.backup(d)
    d.close(); c.close()
    os.chmod(dst, 0o600)


def snapshot(name: str):
    dst = SNAPS / name
    if dst.exists():
        shutil.rmtree(dst)
    dst.mkdir(parents=True)
    manifest = {'name': name, 'created': time.strftime('%Y-%m-%dT%H:%M:%S%z'), 'db': {}, 'files': {}, 'dirs': {}}
    for db in DB_FILES:
        src = PROFILE / db
        if src.exists():
            sqlite_backup(src, dst / db)
            manifest['db'][db] = sha(dst / db)
    for f in SIMPLE_FILES:
        src = PROFILE / f
        if src.exists():
            shutil.copy2(src, dst / f)
            os.chmod(dst / f, 0o600)
            manifest['files'][f] = sha(dst / f)
    for d in DIRS:
        src = PROFILE / d
        if src.exists():
            shutil.copytree(src, dst / d)
            manifest['dirs'][d] = tree_manifest(dst / d)
    (dst / 'manifest.json').write_text(json.dumps(manifest, indent=2, ensure_ascii=False))
    os.chmod(dst / 'manifest.json', 0o600)
    print('SNAPSHOT', name, json.dumps({k: len(v) for k, v in manifest.items() if isinstance(v, dict)}))


def _remove_db_sidecars(db: Path):
    for suffix in ('-wal', '-shm', '-journal'):
        p = Path(str(db) + suffix)
        if p.exists():
            p.unlink()


def restore(name: str):
    src = SNAPS / name
    manifest = json.loads((src / 'manifest.json').read_text())
    # refuse while a lab agent process is alive (cmdline-based; /proc/*/environ may be unreadable in userns)
    live = []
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
        if ('hermes-adaptive-lab/runtime/venv/bin/python' in (argv[0] if argv else '')
                or 'hermes-adaptive-lab/hermes-agent' in joined):
            live.append(p.name)
    gp = PROFILE / 'gateway.pid'
    if gp.exists():
        try:
            raw = gp.read_text().strip()
            try: gpid = str(json.loads(raw).get('pid'))
            except Exception: gpid = raw.split()[0]
            if gpid not in live and Path('/proc') / gpid and os.path.exists(f'/proc/{gpid}') and not live:
                # pid file stale or live gateway of this profile
                try:
                    st = (Path('/proc') / gpid / 'stat').read_text().split(') ', 1)[1].split(' ')[0]
                    if st != 'Z':
                        live.append(gpid)
                except Exception:
                    pass
        except Exception:
            pass
    if live:
        raise SystemExit('lab process still running: pids ' + ','.join(sorted(set(live))))
    for db in DB_FILES:
        live = PROFILE / db
        _remove_db_sidecars(live)
        if db in manifest.get('db', {}):
            shutil.copy2(src / db, live)
            os.chmod(live, 0o600)
        elif live.exists():
            live.unlink()
    for f in SIMPLE_FILES:
        live = PROFILE / f
        if f in manifest.get('files', {}):
            shutil.copy2(src / f, live)
            os.chmod(live, 0o600)
    for d in DIRS:
        live = PROFILE / d
        if d in manifest.get('dirs', {}):
            if live.exists():
                shutil.rmtree(live)
            shutil.copytree(src / d, live)
    # verify
    bad = []
    for db, want in manifest.get('db', {}).items():
        got = sha(PROFILE / db)
        if got != want:
            bad.append((db, want, got))
    for f, want in manifest.get('files', {}).items():
        if sha(PROFILE / f) != want:
            bad.append((f, want, sha(PROFILE / f)))
    for d, entries in manifest.get('dirs', {}).items():
        got = tree_manifest(PROFILE / d)
        if got != entries:
            bad.append((d, 'tree', 'diff'))
    if bad:
        raise SystemExit(f'restore hash mismatch: {bad}')
    print('RESTORED', name, 'hashes ok')


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('action', choices=['snapshot', 'restore', 'list'])
    ap.add_argument('name', nargs='?')
    a = ap.parse_args()
    if a.action == 'snapshot':
        snapshot(a.name or time.strftime('snap-%Y%m%d-%H%M%S'))
    elif a.action == 'restore':
        restore(a.name)
    else:
        for p in sorted(SNAPS.iterdir()):
            print(p.name)
