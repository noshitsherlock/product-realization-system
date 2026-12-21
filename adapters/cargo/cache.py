"""Fixed, reviewed crates.io cache fetch with no build scripts or source writes."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import threading
import time

MAX_SECONDS = 240
MAX_LOG = 128_000
MAX_CACHE_GROWTH = 1200 * 1024 * 1024
CACHE_FILES = ('.package-cache', '.package-cache-mutate', '.global-cache', '.global-cache-wal', '.global-cache-shm', '.global-cache-journal')


def sandbox_command(spec, *, binary='codex'):
    target, output = Path(spec['target']), Path(spec['output'])
    home = Path(spec['cargo']['cargo_home'])
    original, original_git, core = (Path(spec[key]) for key in ('original','original_git','core'))
    # Cargo's home itself (bin/config/credentials) stays read-only. Only registry
    # data and Cargo's documented-operation bookkeeping files may be written.
    runtime = Path(sys.prefix).resolve()
    filesystem = {':slash_tmp':'read', ':tmpdir':'read', str(Path('/tmp')):'read', str(Path('/private/tmp')):'read',
        str(original):'deny', str(original_git):'deny', str(home):'read',
        str(runtime):'read', str(target):'read', str(output):'write', str(home/'registry'):'write'}
    # A parent deny blocks traversal even with a child allow. Keep the existing
    # trusted interpreter readable and deny every other core entry separately.
    for path in core.iterdir():
        if path.resolve() != runtime:
            filesystem[str(path.resolve())] = 'deny'
    # Snapshot is nested in output: the more specific read rule is required.
    filesystem[str(target)] = 'read'
    for name in CACHE_FILES:
        filesystem[str(home/name)] = 'write'
    for name in ('.codex','.claude','.ssh','.aws','.config','.netrc','.npmrc','.git-credentials','.gnupg','.kube','.docker','.azure','Library/Keychains'):
        filesystem[str((Path.home()/name).resolve())] = 'deny'
    for name in ('credentials','credentials.toml','config','config.toml'):
        filesystem[str(home/name)] = 'deny'
    for parent in (target,*target.parents):
        for name in ('.cargo/config','.cargo/config.toml','rust-toolchain','rust-toolchain.toml'):
            filesystem[str(parent/name)] = 'deny'
    if os.environ.get('CODEX_HOME'):
        filesystem[str(Path(os.environ['CODEX_HOME']).resolve())] = 'deny'
    table = ','.join(json.dumps(k)+'='+json.dumps(v) for k,v in sorted(filesystem.items()))
    profile = ('permissions.delivery-cache={extends=":read-only",network={enabled=true,allow_local_binding=false,'
        'allow_upstream_proxy=false,domains={"index.crates.io"="allow","static.crates.io"="allow"}},filesystem={'+table+'}}')
    marker = output/'guest-started'
    # The sandbox CLI filters inherited env. Set only these fixed Cargo controls
    # inside the isolated trusted wrapper so no auto-install flag can disappear.
    shim = ('import os,sys; f=os.open(sys.argv[1],os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600); os.write(f,b"started"); os.close(f); '
        'os.environ.update(CARGO_HOME=sys.argv[2],RUSTUP_AUTO_INSTALL="0",CARGO_NET_RETRY="1",CARGO_HTTP_TIMEOUT="30",'
        'CARGO_HTTP_MULTIPLEXING="false",CARGO_REGISTRIES_CRATES_IO_PROTOCOL="sparse",CARGO_CACHE_AUTO_CLEAN_FREQUENCY="never",CI="1"); '
        'os.execvpe(sys.argv[3],sys.argv[3:],os.environ)')
    return [binary,'sandbox','--enable','network_proxy','--permission-profile','delivery-cache','-c',profile,'-C',str(target),
        '--',sys.executable,'-I','-c',shim,str(marker),str(home),spec['cargo']['cargo'],'fetch','--locked','--manifest-path',str(target/'Cargo.toml')]


def _validate(spec):
    cargo = spec['cargo']; target = Path(spec['target']); home = Path(cargo['cargo_home'])
    for path, expected in [(target/'Cargo.toml',cargo['manifest_sha256']), (target/'Cargo.lock',cargo['lock_sha256']),
                           (Path(cargo['cargo']).resolve(),cargo['cargo_sha256']), (Path(__file__),cargo['worker_sha256'])]:
        if hashlib.sha256(path.read_bytes()).hexdigest()!=expected:
            raise ValueError('Reviewed fetch input changed.')
    for parent in (target,*target.parents):
        if any((parent/name).exists() or (parent/name).is_symlink() for name in ('.cargo/config','.cargo/config.toml','rust-toolchain','rust-toolchain.toml')):
            raise ValueError('Unreviewed Cargo configuration/toolchain override.')
    for name in ('config','config.toml'):
        if (home/name).exists() or (home/name).is_symlink():
            raise ValueError('Unreviewed Cargo home configuration.')
    for name in ('registry',*CACHE_FILES):
        if (home/name).is_symlink():
            raise ValueError('Linked cache path is unsupported.')


def _cache_bytes(path):
    total = 0
    for directory, dirs, names in os.walk(path, followlinks=False):
        dirs[:] = [name for name in dirs if not (Path(directory)/name).is_symlink()]
        for name in names:
            item = Path(directory)/name
            try:
                if not item.is_symlink(): total += item.stat().st_size
            except FileNotFoundError:
                pass  # Cargo atomically publishes registry/cache entries.
    return total


def main():
    parser=argparse.ArgumentParser(); parser.add_argument('--spec',type=Path,required=True);args=parser.parse_args()
    spec=json.loads(args.spec.read_text());_validate(spec)
    output,target=Path(spec['output']),Path(spec['target'])
    registry = Path(spec['cargo']['cargo_home'])/'registry'
    initial_cache_bytes = _cache_bytes(registry)
    # Parent holds this lease open. Its exit kills this complete process group,
    # including the sandbox and Cargo. No detached download is left behind.
    def lease():
        try:
            while os.read(0,1): pass
        finally:
            os.killpg(os.getpgrp(),signal.SIGTERM)
    threading.Thread(target=lease,daemon=True).start()
    env={key:value for key,value in os.environ.items() if key in {'PATH','HOME','LANG','LC_ALL','TMPDIR','TMP','TEMP','SYSTEMROOT'}}
    env.update(CARGO_HOME=spec['cargo']['cargo_home'],RUSTUP_AUTO_INSTALL='0',CARGO_NET_RETRY='1',CARGO_HTTP_TIMEOUT='30',
               CARGO_HTTP_MULTIPLEXING='false',CARGO_REGISTRIES_CRATES_IO_PROTOCOL='sparse',CARGO_CACHE_AUTO_CLEAN_FREQUENCY='never',CI='1')
    command=sandbox_command(spec)
    stdout_path,stderr_path=output/'cargo-stdout.txt',output/'cargo-stderr.txt'
    result={'returncode':None,'guest_started':False}
    with stdout_path.open('xb') as stdout,stderr_path.open('xb') as stderr:
        process=subprocess.Popen(command,cwd=target,env=env,stdin=subprocess.DEVNULL,stdout=stdout,stderr=stderr)
        deadline=time.monotonic()+MAX_SECONDS; next_storage_check=0
        while process.poll() is None:
            if time.monotonic()>deadline or stdout_path.stat().st_size+stderr_path.stat().st_size>MAX_LOG:
                # The outer supervisor records failure and bounds this group.
                os.killpg(os.getpgrp(),signal.SIGTERM)
            if time.monotonic() >= next_storage_check:
                if _cache_bytes(registry)-initial_cache_bytes > MAX_CACHE_GROWTH:
                    os.killpg(os.getpgrp(),signal.SIGTERM)
                next_storage_check=time.monotonic()+1
            time.sleep(.2)
        result.update(returncode=process.returncode,guest_started=(output/'guest-started').is_file())
        # A short-lived child may finish between polls. Check the final sizes
        # before granting success, and keep only bounded diagnostic prefixes.
        oversized = stdout_path.stat().st_size+stderr_path.stat().st_size > MAX_LOG
        if oversized:
            stdout.truncate(min(stdout_path.stat().st_size,MAX_LOG//2))
            stderr.truncate(min(stderr_path.stat().st_size,MAX_LOG//2))
            result.update(returncode=1,error='Cargo output exceeded its reviewed bound.',output_truncated=True)
        if _cache_bytes(registry)-initial_cache_bytes > MAX_CACHE_GROWTH:
            result.update(returncode=1,error='Cargo cache growth exceeded its reviewed bound.')
    _validate(spec)
    (output/'result.json').write_text(json.dumps(result))
    if result['returncode'] or not result['guest_started']:
        raise SystemExit(1)


if __name__=='__main__': main()
