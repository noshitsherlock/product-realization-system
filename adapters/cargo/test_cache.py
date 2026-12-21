#!/usr/bin/env python3
"""Fixed cache worker contracts; optional actual sandbox probe uses fake Cargo only."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import unittest

CORE = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(CORE))
from adapters.cargo.cache import sandbox_command, _validate, CACHE_FILES


class CacheWorkerTests(unittest.TestCase):
    def build(self):
        temporary=tempfile.TemporaryDirectory(prefix='cargo-worker-contract-');self.addCleanup(temporary.cleanup)
        base=Path(temporary.name).resolve(); original=base/'original'; original.mkdir();(original/'.git').mkdir()
        (original/'secret').write_text('ORIGINAL MUST NOT BE READ');(original/'.git'/'secret').write_text('GIT MUST NOT BE READ')
        source=base/'source';source.mkdir();(source/'Cargo.toml').write_text('[package]\nname="fixture"\nversion="0.1.0"\n')
        (source/'Cargo.lock').write_text('version=4\n')
        output=base/'output';output.mkdir();home=base/'cargo-home';home.mkdir();(home/'registry').mkdir();(home/'bin').mkdir()
        tool=base/'cargo';tool.write_text('#!/bin/sh\nexit 0\n');tool.chmod(0o755)
        worker=CORE/'adapters/cargo/cache.py'
        sha=lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
        spec=dict(core=str(CORE),original=str(original),original_git=str(original/'.git'),target=str(source),output=str(output),
                  cargo=dict(cargo=str(tool),cargo_home=str(home),cargo_sha256=sha(tool),manifest_sha256=sha(source/'Cargo.toml'),
                             lock_sha256=sha(source/'Cargo.lock'),worker_sha256=sha(worker)))
        return base,spec

    def test_only_fixed_fetch_and_registry_domains_with_read_only_source(self):
        _,spec=self.build(); command=sandbox_command(spec,binary='/reviewed/codex');profile=command[command.index('-c')+1]
        self.assertIn('domains={"index.crates.io"="allow","static.crates.io"="allow"}',profile)
        self.assertIn('allow_local_binding=false',profile);self.assertIn('allow_upstream_proxy=false',profile)
        self.assertIn(json.dumps(spec['target'])+'="read"',profile)
        self.assertIn(json.dumps(spec['original'])+'="deny"',profile)
        self.assertIn(json.dumps(spec['cargo']['cargo_home'])+'="read"',profile)
        self.assertEqual(command[-4:],['fetch','--locked','--manifest-path',str(Path(spec['target'])/'Cargo.toml')])
        for name in ('credentials','credentials.toml','config','config.toml'):
            self.assertIn(json.dumps(str(Path(spec['cargo']['cargo_home'])/name))+'="deny"',profile)

    def test_worker_rejects_changed_tool_manifest_lock_and_global_config(self):
        _,spec=self.build();_validate(spec)
        for name in ('Cargo.toml','Cargo.lock'):
            path=Path(spec['target'])/name;data=path.read_bytes();path.write_bytes(data+b'\n# changed')
            with self.assertRaises(ValueError):_validate(spec)
            path.write_bytes(data)
        config=Path(spec['cargo']['cargo_home'])/'config.toml';config.write_text('[net]\noffline=false\n')
        with self.assertRaises(ValueError):_validate(spec)

    @unittest.skipUnless(os.environ.get('DELIVERY_CARGO_SANDBOX_PROBE')=='1' and shutil.which('codex'),'Explicit model-free sandbox probe not requested.')
    def test_actual_sandbox_boundaries_without_registry_or_cargo_download(self):
        base,spec=self.build(); listener=socket.socket();listener.bind(('127.0.0.1',0));listener.listen();listener.settimeout(.2)
        self.addCleanup(listener.close);port=listener.getsockname()[1]
        tool=Path(spec['cargo']['cargo']);target=Path(spec['target']);output=Path(spec['output']);home=Path(spec['cargo']['cargo_home'])
        code = '''import json,os,socket,sys
from pathlib import Path
spec=json.loads(SPEC)
checks={}
def denied(name, fn):
 try: fn();checks[name]=False
 except (PermissionError,OSError): checks[name]=True
source=Path(spec['target']);home=Path(spec['cargo']['cargo_home']);original=Path(spec['original']);out=Path(spec['output'])
assert sys.argv[1:]==['fetch','--locked','--manifest-path',str(source/'Cargo.toml')]
assert os.environ['RUSTUP_AUTO_INSTALL']=='0'
checks['source_read']=bool((source/'Cargo.toml').read_text())
denied('source_write',lambda:(source/'Cargo.toml').write_text('BAD'))
denied('original_read',lambda:(original/'secret').read_text())
denied('git_read',lambda:(original/'.git'/'secret').read_text())
denied('original_write',lambda:(original/'bad').write_text('BAD'))
denied('cargo_bin_write',lambda:(home/'bin'/'bad').write_text('BAD'))
denied('cargo_config_write',lambda:(home/'config.toml').write_text('BAD'))
denied('core_read',lambda:(Path(spec['core'])/'README.md').read_text())
denied('loopback',lambda:socket.create_connection(('127.0.0.1',PORT),timeout=2))
(home/'registry'/'fixture-cache').write_text('Synthetic cache write; no registry request')
checks['cache_write']=(home/'registry'/'fixture-cache').read_text().startswith('Synthetic')
for name in CACHE_FILES:(home/name).write_text('Synthetic Cargo bookkeeping')
checks['cache_metadata_write']=all((home/name).exists() for name in CACHE_FILES)
checks['no_build_script']=not (source/'build-script-ran').exists()
(out/'proof.json').write_text(json.dumps(checks))
raise SystemExit(0 if all(checks.values()) else 1)
'''.replace('SPEC',repr(json.dumps(spec))).replace('PORT',str(port)).replace('CACHE_FILES',repr(CACHE_FILES))
        tool.write_text('#!'+sys.executable+'\n'+code);tool.chmod(0o755)
        spec['cargo']['cargo_sha256']=hashlib.sha256(tool.read_bytes()).hexdigest()
        (target/'build.rs').write_text('THIS IS A NEVER-RUN BUILD SCRIPT SENTINEL')
        spec_path=base/'spec.json';spec_path.write_text(json.dumps(spec))
        process=subprocess.Popen([sys.executable,'-I',str(CORE/'adapters/cargo/cache.py'),'--spec',str(spec_path)],
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,start_new_session=True)
        try:
            process.wait(timeout=45)
            stdout=process.stdout.read().decode();stderr=process.stderr.read().decode()
            details=''.join(path.read_text() for path in [output/'cargo-stdout.txt',output/'cargo-stderr.txt',output/'proof.json'] if path.exists())
            self.assertEqual(process.returncode,0,stdout+stderr+details)
            proof=json.loads((output/'proof.json').read_text());self.assertTrue(all(proof.values()),proof)
            self.assertEqual(len(proof),12)
            with self.assertRaises(socket.timeout):listener.accept()
            self.assertEqual(json.loads((output/'result.json').read_text()),{'returncode':0,'guest_started':True})
        finally:
            if process.poll() is None:
                import signal
                os.killpg(process.pid,signal.SIGKILL);process.wait()
            for stream in (process.stdin,process.stdout,process.stderr):
                if stream:stream.close()


if __name__=='__main__':unittest.main()
