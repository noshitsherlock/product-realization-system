"""Reviewed, task-bound GUI filter repair and native evidence handoff.

No product edits or role calls happen during preparation, capacity review or
verifier registration. The ordinary correction and host-verification guards
retain ownership of their respective execution paths.
"""
from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
import re
import os
import shutil
import stat
import sys

from delivery.project_setup import _directory, _read
from delivery.work import WorkError, atomic_json, digest, git, now

CORE = Path(__file__).resolve().parents[1]
LIMITS = {'max_invocations':6,'fix_limit':2}
ALLOWED_FILES = ['README.md','src/gui.rs','src/gui/preferences.rs']
DRIVER = 'adapters/native/gui_filter_preferences.py'
BASELINE = 'adapters/native/gui_filter_baseline.rs'
TEST_NAME = 'gui::tests::native_filter_verification'


def _actor(value):
    if not isinstance(value,str) or not value.strip() or len(value.encode())>200 or any(ord(c)<32 or ord(c)==127 for c in value):
        raise WorkError('Name the operator authorizing this exact native verification decision.')
    return value.strip()


def _tool(path):
    original=Path(path)
    if not original.is_absolute() or not os.access(original,os.X_OK):raise WorkError('A reviewed verification tool is missing or not executable.')
    resolved=original.resolve(strict=True)
    descriptor=os.open(resolved,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(descriptor,'rb') as stream:
        before=os.fstat(stream.fileno())
        if not stat.S_ISREG(before.st_mode) or before.st_size>512*1024*1024:raise WorkError('Verification tool exceeds the regular-file bound.')
        sha=hashlib.sha256()
        while chunk:=stream.read(1024*1024):sha.update(chunk)
        after=os.fstat(stream.fileno())
        if (before.st_size,before.st_mtime_ns,before.st_ctime_ns)!=(after.st_size,after.st_mtime_ns,after.st_ctime_ns):raise WorkError('Verification tool changed while reading.')
    return {'path':str(original),'sha256':sha.hexdigest()}


class GuiFilterVerification:
    def __init__(self, work):
        self.work=work
        self.directory=work.directory/'gui-filter-verification'

    def prepared(self):
        path=self.directory/'contract.json'
        return path.exists() or path.is_symlink()

    def prepared_gate(self,state):
        if state.get('gui_filter_verification_active') or not self.prepared():return None
        try:
            self._current(state)
        except (WorkError,OSError,ValueError,TypeError,KeyError) as error:
            return 'The prepared native-filter repair needs inspection before further QA: '+str(error)
        return 'Review the exact native-filter source repair and its six-step/two-repair allowance, then explicitly start that reviewed repair. Generic Resume or source corrections cannot spend a role step outside this contract.'

    def _record(self,name):
        path=self.directory/name
        if not path.exists() and not path.is_symlink():return None
        value=json.loads(_read(path,4*1024*1024))
        if not isinstance(value,dict) or value.get('hash')!=digest(value.get('binding')):
            raise WorkError('Native filter review metadata changed; prepare a new exact review.')
        return value['binding']

    def _save(self,name,binding):
        _directory(self.directory,create=True)
        path=self.directory/name
        if path.exists() or path.is_symlink():
            previous=self._record(name);archive=self.directory/(path.stem+'-'+digest(previous)+'.json')
            if not archive.exists() and not archive.is_symlink():archive.write_bytes(_read(path,4*1024*1024))
        atomic_json(path,{'binding':binding,'hash':digest(binding)})

    def _toolkit(self,contract,*,verify_files=True):
        if (not isinstance(contract,dict) or set(contract)!={'schema_version','baseline_commit','harness_instructions','test_name','toolkit_files','effects'}
                or contract['schema_version']!=1 or contract['test_name']!=TEST_NAME
                or not isinstance(contract['baseline_commit'],str) or not re.fullmatch('[a-f0-9]{40,64}',contract['baseline_commit'])
                or not isinstance(contract['harness_instructions'],str) or not contract['harness_instructions'].strip()
                or len(contract['harness_instructions'].encode())>24000):
            raise WorkError('Use the fixed native-filter harness contract, exact baseline and bounded reviewed instructions.')
        items=contract['toolkit_files'];effects=contract['effects']
        if (not isinstance(items,list) or not 2<=len(items)<=8 or not isinstance(effects,list) or not 1<=len(effects)<=16
                or any(not isinstance(s,str) or not s.strip() or len(s)>500 for s in effects)):
            raise WorkError('Review the exact helper files and bounded local effects.')
        seen=set()
        for item in items:
            if not isinstance(item,dict) or set(item)!={'path','sha256'}:raise WorkError('Every helper needs its fixed core path and SHA-256.')
            name=item['path'];relative=Path(name) if isinstance(name,str) else Path()
            if (not isinstance(name,str) or not name.startswith('adapters/native/gui_filter_') or relative.is_absolute()
                    or '..' in relative.parts or str(relative)!=name or relative.suffix not in {'.py','.rs','.json'} or name in seen):
                raise WorkError('Only the fixed native-filter toolkit files may enter this contract.')
            if not isinstance(item['sha256'],str) or not re.fullmatch('[a-f0-9]{64}',item['sha256']):raise WorkError('Every fixed helper needs an exact SHA-256 identity.')
            seen.add(name);path=CORE/relative
            if verify_files:_directory(path.parent)
            if verify_files and hashlib.sha256(_read(path,2*1024*1024)).hexdigest()!=item['sha256']:
                raise WorkError('Native verification toolkit changed; prepare and review the current exact bytes.')
        if not {DRIVER,BASELINE}<=seen:raise WorkError('The fixed driver and baseline helper must both be reviewed.')

    def _effective_contract(self,state,binding):
        contract=copy.deepcopy(binding['contract']);correction=self._record('toolkit-correction.json')
        if not correction:return contract,None
        _actor(correction.get('actor'))
        if (correction.get('schema_version')!=1 or not isinstance(correction.get('reason'),str) or not correction['reason'].strip()
                or len(correction['reason'].encode())>4000 or correction.get('original_contract_hash')!=digest(binding) or correction.get('candidate')!=state['expected_fingerprint']
                or correction.get('definition_digest')!=state['definition_digest'] or correction.get('scope_hash')!=binding['scope_hash']
                or correction.get('criteria_digest')!=digest(binding['criteria']) or correction.get('old_toolkit_files')!=binding['contract']['toolkit_files']
                or correction.get('attempts_digest')!=digest(state['attempts'][:5]) or correction.get('limits')!=LIMITS):
            raise WorkError('The reviewed toolkit correction does not match this repaired candidate, original contract and history.')
        old={item['path']:item['sha256'] for item in binding['contract']['toolkit_files']}
        new=correction.get('toolkit_files')
        if not isinstance(new,list) or {item.get('path') for item in new if isinstance(item,dict)}!=set(old):
            raise WorkError('A toolkit correction cannot add or remove helper files.')
        if any(item.get('sha256')!=old.get(item.get('path')) and item.get('path') not in {DRIVER,BASELINE} for item in new):
            raise WorkError('Only the fixed driver and baseline fixture may change in this reviewed correction.')
        contract['toolkit_files']=copy.deepcopy(new)
        return contract,correction

    def _basis(self,state,contract,prepared_limits):
        from delivery.qa_corrections import QACorrections
        from delivery.accepted_handoff import AcceptedHandoff
        review=QACorrections(self.work)._review(state,require_capacity=False)
        self._toolkit(contract)
        criteria=state['proposal']['acceptance_criteria']
        if len(criteria)!=10 or len(state['attempts'])!=4 or state['fix_rounds']!=1:
            raise WorkError('This reviewed native-filter repair requires its original ten criteria, four used steps and one used repair round.')
        if prepared_limits!={'max_invocations':5,'fix_limit':1}:
            raise WorkError('The native-filter repair preserves the original five-step, one-repair allowance before its exact extension.')
        baseline=git(self.work.target,'rev-parse','--verify','HEAD')
        if baseline!=contract['baseline_commit']:
            raise WorkError('The immutable baseline HEAD changed; review the baseline and contract again.')
        files=AcceptedHandoff(self.work)._files();manifest=AcceptedHandoff._manifest(files)
        if not set(ALLOWED_FILES)<={item['path'] for item in manifest}:
            raise WorkError('The three reviewed product files must already exist for this bounded repair.')
        return {'schema_version':1,'target':str(self.work.target),'run_id':self.work.run_id,
            'candidate':review['candidate'],'definition_digest':state['definition_digest'],'scope_hash':state['approval']['scope_hash'],
            'qa_hash':review['qa_hash'],'qa_report':copy.deepcopy(state['reports']['qa']),
            'criteria':copy.deepcopy(criteria),'allowed_files':list(ALLOWED_FILES),'source_manifest':manifest,
            'baseline_commit':baseline,'baseline_tree':git(self.work.target,'rev-parse',baseline+'^{tree}'),
            'used_calls':4,'used_fixes':1,'attempts_digest':digest(state['attempts']),
            'prepared_limits':dict(prepared_limits),'required_limits':dict(LIMITS),'contract':copy.deepcopy(contract),
            'boundary':'Repair the recorded material and low preference-I/O findings and meaningful GUI regression/evidence support only in the three listed files. Preserve all original criteria, CLI and stopping behavior. Run frozen checks, then pause for the separately reviewed verifier; no automatic QA, acceptance or release.'}

    def _current(self,state):
        saved=self._record('contract.json')
        if not saved:raise WorkError('Prepare the exact native-filter repair and harness contract first.')
        expected=self._basis(state,saved.get('contract'),saved.get('prepared_limits'))
        if saved!=expected:raise WorkError('Native filter findings, source, scope, baseline or toolkit changed; review the contract again.')
        return saved

    @staticmethod
    def _pending(binding):
        return {'action':'gui_filter_repair','phase':'qa','candidate':binding['candidate'],
                'contract_hash':digest(binding),'qa_hash':binding['qa_hash']}

    def prepare_contract(self,candidate,contract):
        """Trusted factory/operator only; this accepts no browser-provided commands."""
        with self.work.locked():
            state=self.work.load();current=self.work.effective_limits(state)
            if candidate!=state['expected_fingerprint'] or current!={'max_invocations':5,'fix_limit':1}:
                raise WorkError('Prepare this contract only for the current candidate before the exact six-step/two-repair extension.')
            if state.get('extensions') and state['extensions'][-1].get('approval') is None:
                raise WorkError('Resolve the pending exact allowance review before replacing this contract.')
            binding=self._basis(state,contract,current);self._save('contract.json',binding)
            return {'contract_hash':digest(binding),'binding':binding}

    def capacity_pending(self,state):
        binding=self._current(state);records=state.get('extensions',[])
        if not records or records[-1]['approval'] is not None:raise WorkError('No pending native-filter repair allowance review exists.')
        proposal=records[-1]['proposal'];expected=self._pending(binding)
        if proposal.get('next_action')!=expected or proposal.get('proposed_limits')!=LIMITS:
            raise WorkError('The pending allowance does not match the exact native-filter repair contract.')
        return expected

    def prepare_capacity(self,candidate,contract_hash):
        with self.work.locked():
            state=self.work.load();binding=self._current(state);current=self.work.effective_limits(state)
            if candidate!=binding['candidate'] or contract_hash!=digest(binding) or current!=binding['prepared_limits']:
                raise WorkError('Review the exact unchanged native-filter repair before preparing its allowance.')
            records=state.get('extensions',[])
            if records and records[-1]['approval'] is None:raise WorkError('Review the existing pending allowance; it will not be overwritten.')
            self.work._validate_extension_limits(current,LIMITS)
            reason=('Authorize exactly six cumulative AI steps and two repair rounds: four steps and one repair are already consumed. '
                'Reserve one engineer repair and one final independent QA assessment. The repair pauses after frozen checks for separately reviewed native verification. '
                'No role call, repair round, verifier, QA or acceptance starts from approving this allowance. Contract: '+contract_hash)
            proposal={'number':len(records)+1,'target':str(self.work.target),'run_id':self.work.run_id,
                'definition_digest':state['definition_digest'],'proposal_digest':digest(state['proposal']),
                'scope_approval':state['approval'],'candidate':candidate,'used':{'max_invocations':4,'fix_limit':1},
                'current_limits':current,'proposed_limits':dict(LIMITS),'reason':reason,'blocked_reason':state['reason'],
                'next_action':self._pending(binding),'checkpoint':self.work._extension_checkpoint(state),'events_digest':digest(state['events'])}
            stem=self.work.directory/'extensions'/f'{proposal["number"]:02d}';_directory(stem.parent,create=True)
            if any(path.exists() or path.is_symlink() for path in (stem.with_suffix('.json'),stem.with_suffix('.md'))):raise WorkError('Allowance review history already exists.')
            atomic_json(stem.with_suffix('.json'),{'extension_hash':digest(proposal),'proposal':proposal})
            with stem.with_suffix('.md').open('x') as stream:stream.write(self.work._extension_markdown(proposal))
            state.setdefault('extensions',[]).append({'proposal':proposal,'approval':None})
            self.work.save(state,'extension.proposed',{'number':proposal['number'],'extension_hash':digest(proposal)})
            return {'extension_hash':digest(proposal),'proposal':proposal}

    def _approved(self,state,binding):
        records=state.get('extensions',[])
        if (not records or records[-1].get('approval') is None or records[-1]['proposal'].get('next_action')!=self._pending(binding)
                or records[-1]['proposal'].get('proposed_limits')!=LIMITS or self.work.effective_limits(state)!=LIMITS):
            raise WorkError('Approve the exact six-step/two-repair allowance before starting this native-filter repair.')
        self.work._assert_extension_artifacts(records[-1])

    def repair_context(self,state,contract_hash):
        binding=self._current(state)
        if contract_hash!=digest(binding):raise WorkError('The exact native-filter correction contract changed.')
        self._approved(state,binding)
        return {'contract_hash':contract_hash,'source_candidate':binding['candidate']}

    def request_repair(self,candidate,contract_hash,actor):
        actor=_actor(actor)
        with self.work.locked():
            state=self.work.load();binding=self._current(state);self.repair_context(state,contract_hash)
            if candidate!=binding['candidate']:raise WorkError('The native-filter correction candidate changed.')
            qa_hash=binding['qa_hash']
        from delivery.qa_corrections import QACorrections
        return QACorrections(self.work).request(qa_hash,candidate,actor,verification_contract=contract_hash)

    def context(self,state,*,verify_toolkit=True):
        active=state.get('gui_filter_verification_active') or {};binding=self._record('contract.json')
        if not binding or active!={'contract_hash':digest(binding),'source_candidate':binding['candidate']}:
            raise WorkError('The active native-filter repair contract is missing or changed.')
        contract,correction=self._effective_contract(state,binding)
        self._toolkit(contract,verify_files=verify_toolkit);self.work._assert_source(state);self._approved(state,binding)
        from delivery.qa_dispositions import QADispositions
        if (binding['definition_digest']!=state['definition_digest'] or binding['scope_hash']!=QADispositions(self.work)._scope(state)
                or binding['criteria']!=state['proposal']['acceptance_criteria'] or state['fix_rounds']!=2
                or digest(state['attempts'][:4])!=binding['attempts_digest']
                or git(self.work.target,'rev-parse','HEAD')!=binding['baseline_commit']):
            raise WorkError('The native-filter repair scope, history, allowance or immutable baseline changed.')
        return {'contract_hash':digest(binding),'baseline_commit':binding['baseline_commit'],'baseline_tree':binding['baseline_tree'],
                'criteria':binding['criteria'],'allowed_files':binding['allowed_files'],'boundary':binding['boundary'],
                'harness_instructions':binding['contract']['harness_instructions'],'test_name':TEST_NAME,
                'toolkit_files':contract['toolkit_files'],'toolkit_correction':copy.deepcopy(correction),
                'toolkit_correction_hash':digest(correction) if correction else None}

    def verify_repair_result(self,state,*,verify_toolkit=True):
        self.context(state,verify_toolkit=verify_toolkit);binding=self._record('contract.json');attempts=state['attempts']
        if len(attempts)<5 or len(attempts)>6:raise WorkError('This contract permits only engineer step five and final QA step six.')
        repair=attempts[4]
        if (repair.get('number')!=5 or repair.get('role')!='engineer' or repair.get('status')!='completed'
                or repair.get('source_before')!=binding['candidate'] or repair.get('source_after')!=state['expected_fingerprint']):
            raise WorkError('The repaired candidate must come from the single reviewed engineer step.')
        from delivery.accepted_handoff import AcceptedHandoff
        before={item['path']:item for item in binding['source_manifest']}
        after={item['path']:item for item in AcceptedHandoff._manifest(AcceptedHandoff(self.work)._files())}
        changed={name for name in set(before)|set(after) if before.get(name)!=after.get(name)}
        if changed-set(ALLOWED_FILES):raise WorkError('The engineer changed source outside the three reviewed native-filter repair files.')
        return {'candidate':state['expected_fingerprint'],'contract_hash':digest(binding),'changed_files':sorted(changed)}

    def review_toolkit_correction(self,candidate,original_contract_hash,toolkit_files,reason,actor):
        """Trusted operator only: review a fixed helper correction before registration.

        This accepts no command, product patch, criterion or browser payload.
        The engineer's original contract and source handoff stay immutable.
        """
        actor=_actor(actor)
        if not isinstance(reason,str) or not reason.strip() or len(reason.encode())>4000:
            raise WorkError('Explain the concrete fixed-schema/baseline helper correction.')
        with self.work.locked():
            state=self.work.load();binding=self._record('contract.json')
            if (not binding or original_contract_hash!=digest(binding) or candidate!=state['expected_fingerprint']
                    or state.get('status')!='blocked' or state.get('phase')!='qa' or state.get('inflight')
                    or len(state['attempts'])!=5 or state.get('acceptance') or state.get('closure')):
                raise WorkError('Review toolkit correction only for the repaired, stopped fifth-step candidate and exact original contract.')
            self.verify_repair_result(state,verify_toolkit=False)
            from delivery.project_checks import assert_passing_checks
            assert_passing_checks(self.work,state,candidate)
            if self._record('registered.json'):
                raise WorkError('Verification is already registered; toolkit correction cannot change its reviewed authority.')
            host=self.work.directory/'verification'
            if any((host/name).exists() or (host/name).is_symlink() for name in ('recipe.json','required.json','journal.json','attempts')):
                raise WorkError('A host registration or execution already exists; preserve its frozen helper and prepare a separate review.')
            if self._record('toolkit-correction.json'):
                raise WorkError('A toolkit correction is already reviewed. Preserve that decision and prepare a separate correction scope.')
            old={item['path']:item['sha256'] for item in binding['contract']['toolkit_files']}
            corrected=copy.deepcopy(binding['contract']);corrected['toolkit_files']=copy.deepcopy(toolkit_files)
            self._toolkit(corrected)
            new={item['path']:item['sha256'] for item in corrected['toolkit_files']}
            changed={name for name in set(old)|set(new) if old.get(name)!=new.get(name)}
            if set(new)!=set(old) or not changed or changed-{DRIVER,BASELINE}:
                raise WorkError('Review only changed bytes for the same fixed driver and baseline helper paths; no additional helper is permitted.')
            correction={'schema_version':1,'original_contract_hash':original_contract_hash,'candidate':candidate,
                'definition_digest':state['definition_digest'],'scope_hash':binding['scope_hash'],'criteria_digest':digest(binding['criteria']),
                'old_toolkit_files':copy.deepcopy(binding['contract']['toolkit_files']),'toolkit_files':copy.deepcopy(toolkit_files),
                'changed_files':sorted(changed),'attempts_digest':digest(state['attempts']),'limits':dict(LIMITS),
                'reason':reason.strip(),'actor':actor,'at':now()}
            # Keep the original reviewed contract and any unregistered helper
            # review byte-for-byte; the new effective spec invalidates old hashes.
            original=self.directory/'contract.json';archive=self.directory/('contract-original-'+original_contract_hash+'.json')
            if not archive.exists() and not archive.is_symlink():archive.write_bytes(_read(original,4*1024*1024))
            previous=self._record('verification-review.json')
            if previous:
                archive=self.directory/('verification-review-'+digest(previous)+'.json')
                if not archive.exists() and not archive.is_symlink():archive.write_bytes(_read(self.directory/'verification-review.json',4*1024*1024))
            self._save('toolkit-correction.json',correction)
            return {'correction_hash':digest(correction),'binding':correction,'contract_hash':original_contract_hash,'candidate':candidate}

    def authorize_role(self,state,role):
        """The approved two remaining slots are one repair, then final QA only."""
        self.context(state)
        expected={'engineer':(4,5),'qa':(5,6)}.get(role)
        if not expected or (len(state['attempts']),self.work.next_attempt_number(state))!=expected:
            raise WorkError('This reviewed native-filter repair permits only engineer step five and final QA step six. No additional role call was started.')
        if role=='qa':
            reason=self.gate(state)
            if reason:raise WorkError(reason)

    def gate(self,state):
        if not state.get('gui_filter_verification_active'):return None
        try:
            self.verify_repair_result(state)
            registered=self._record('registered.json')
            if not registered or registered.get('contract_hash')!=state['gui_filter_verification_active']['contract_hash'] or registered.get('candidate')!=state['expected_fingerprint']:
                return 'The reviewed source repair and frozen checks finished. Prepare and review native GUI filter verification, then explicitly run it before sending this version to independent QA.'
            from delivery.host_verification import HostVerification
            host=HostVerification(self.work);receipt=host.context(state)
            if not receipt or receipt['recipe_hash']!=registered['recipe_hash']:
                return 'Run the exact registered native GUI filter verification. Its matching passing observations are required before the separate final independent QA step.'
            return None
        except (WorkError,OSError,ValueError,TypeError,KeyError) as error:
            return str(error)

    def _verification_basis(self,state,candidate):
        if (state.get('status')!='blocked' or state.get('phase')!='qa' or state.get('inflight')
                or candidate!=state['expected_fingerprint']):
            raise WorkError('Prepare native verification only for the repaired, stopped QA candidate.')
        repaired=self.verify_repair_result(state);binding=self._record('contract.json')
        contract,correction=self._effective_contract(state,binding)
        from delivery.project_checks import assert_passing_checks
        assert_passing_checks(self.work,state,candidate)
        from delivery.accepted_handoff import AcceptedHandoff
        checks=[]
        for item in state['check_results']:
            checks.append({'argv':item['argv'],'returncode':item['returncode'],'candidate':item['candidate'],
                'directory':item['directory'],'output':{name:{key:value for key,value in item['output_identity'][name].items()
                    if key in {'sha256','size'}} for name in ('stdout','stderr')}})
        executable=Path(sys.executable).resolve();_directory(executable.parent)
        cargo_paths={item['argv'][0] for item in state['check_results']}
        if len(cargo_paths)!=1 or Path(next(iter(cargo_paths))).name not in {'cargo','cargo.exe'}:
            raise WorkError('The fixed native-filter verifier needs the approved Cargo frozen-check executable.')
        cargo=_tool(next(iter(cargo_paths)));cargo['cargo_home']=str(_directory(Path.home()/'.cargo'))
        codex_path=shutil.which('codex')
        if not codex_path:raise WorkError('The protected native-check runtime is unavailable; no verification can run.')
        codex=_tool(codex_path)
        return {'schema_version':1,'core':str(CORE),'target':str(self.work.target),'run_id':self.work.run_id,
            'original_git':str(self.work.root.parent),'cargo':cargo,'codex':codex,
            'candidate':candidate,'definition_digest':state['definition_digest'],'scope_hash':binding['scope_hash'],
            'contract_hash':repaired['contract_hash'],'criteria':binding['criteria'],'baseline_commit':binding['baseline_commit'],
            'baseline_tree':binding['baseline_tree'],'test_name':TEST_NAME,
            'baseline_test_name':'gui::tests::native_filter_baseline_verification',
            'viewports':[{'width':1440,'height':960},{'width':900,'height':760}],
            'source_manifest':AcceptedHandoff._manifest(AcceptedHandoff(self.work)._files()),
            'frozen_checks':checks,'contract':contract,'toolkit_correction_hash':digest(correction) if correction else None,
            'executable':{'path':str(executable),'sha256':hashlib.sha256(_read(executable,32*1024*1024)).hexdigest()},
            'timeout_seconds':1800}

    def prepare_verification(self,candidate):
        with self.work.locked():
            state=self.work.load();spec=self._verification_basis(state,candidate)
            raw=(json.dumps(spec,ensure_ascii=False,sort_keys=True,indent=2)+'\n').encode()
            spec_hash=hashlib.sha256(raw).hexdigest();_directory(self.directory,create=True)
            path=self.directory/('spec-'+spec_hash+'.json')
            if path.exists() or path.is_symlink():
                if _read(path,4*1024*1024)!=raw:raise WorkError('An existing verification specification changed.')
            else:
                with path.open('xb') as stream:stream.write(raw)
            review={'spec':spec,'spec_sha256':spec_hash,'spec_path':str(path),
                'command':[spec['executable']['path'],'-I','{recipe_root}/gui_filter_preferences.py','--spec','{recipe_root}/spec.json','--output','{output}'],
                'effects':spec['contract']['effects'],'timeout_seconds':1800}
            self._save('verification-review.json',review)
            return dict(review,review_hash=digest(review))

    def _current_verification(self,state,candidate,review_hash):
        review=self._record('verification-review.json')
        if not review or digest(review)!=review_hash or review.get('spec')!=self._verification_basis(state,candidate):
            raise WorkError('The native verification candidate, scope, checks, baseline or toolkit changed; prepare a new exact review.')
        path=Path(review.get('spec_path',''))
        if path.parent!=self.directory or path.name!='spec-'+review['spec_sha256']+'.json':
            raise WorkError('Unsafe native verification specification path.')
        if hashlib.sha256(_read(path,4*1024*1024)).hexdigest()!=review['spec_sha256']:
            raise WorkError('The reviewed native verification specification changed.')
        return review

    def register_verification(self,candidate,review_hash,actor):
        actor=_actor(actor)
        with self.work.locked():
            state=self.work.load();review=self._current_verification(state,candidate,review_hash)
            files=[{'source':str(CORE/item['path']),'path':Path(item['path']).name} for item in review['spec']['contract']['toolkit_files']]
            files.append({'source':review['spec_path'],'path':'spec.json'})
            expected_files={Path(item['path']).name:item['sha256'] for item in review['spec']['contract']['toolkit_files']}
            expected_files['spec.json']=review['spec_sha256']
            recipe={'schema_version':1,'id':'gui-filter-preferences-v1','title':'Verify remembered GUI filters',
                'description':'Drive candidate and immutable-baseline GUI controls in an isolated equivalent desktop harness. This is not an OS-window or physical desktop observation.',
                'effects':review['effects'],'checks':[{'id':f'ac-{index:02d}','title':criterion} for index,criterion in enumerate(review['spec']['criteria'],1)],
                'argv':review['command'],'files':files,'timeout_seconds':1800}
        # HostVerification owns its registration lock and immutable bundle. No
        # native process starts here. Revalidate exact bytes after it freezes.
        from delivery.host_verification import HostVerification
        host=HostVerification(self.work);host.register(recipe,actor)
        with self.work.locked():
            state=self.work.load();self._current_verification(state,candidate,review_hash)
            frozen=host._recipe();definition=frozen['definition']
            if (definition['candidate']!=candidate or definition['definition_digest']!=state['definition_digest']
                    or definition['files']!=expected_files or definition['argv']!=review['command']
                    or definition['executable']!=review['spec']['executable'] or definition['id']!='gui-filter-preferences-v1'):
                raise WorkError('The registered helper differs from the exact reviewed native verification. No execution or QA is authorized.')
            registered={'candidate':candidate,'contract_hash':review['spec']['contract_hash'],
                'review_hash':review_hash,'recipe_hash':frozen['recipe_hash'],'actor':actor,'at':now()}
            self._save('registered.json',registered)
        return self.view()

    def view(self):
        result={'supported':False,'status':'unavailable','reason':None,'candidate':None,'contract_hash':None,'review':None,
                'can_prepare_capacity':False,'can_approve_capacity':False,'extension_hash':None,'can_request_repair':False,
                'can_prepare_verification':False,'can_register_verification':False,'verification_review':None}
        try:
            state=self.work.load();saved=self._record('contract.json')
            if not saved:return result
            result.update(supported=True,candidate=state['expected_fingerprint'],contract_hash=digest(saved),review=saved)
            if state.get('gui_filter_verification_active'):
                if state.get('status') in {'awaiting_acceptance','accepted','closed_not_accepted','closed','retired'}:
                    result.update(status='completed' if state.get('status') in {'awaiting_acceptance','accepted'} else 'historical',
                        reason='Native verification and independent QA belong to this saved candidate. Review acceptance and delivery as separate records.'
                            if state.get('status') in {'awaiting_acceptance','accepted'} else 'The native repair and verification records remain historical. This closed run starts no further work.')
                    return result
                inflight=state.get('inflight') or {}
                if (state.get('status')=='running' and state.get('phase') in {'engineer','checks'}
                        and inflight.get('role')=={'engineer':'engineer','checks':'checks'}[state['phase']]):
                    result.update(status='repair_running',reason='The reviewed engineer repair or frozen-check attempt is recorded in progress. Follow Activity for observed work. Source changes are expected before the completed engineer handoff; verification and independent QA have not run.')
                    return result
                self.context(state)
                if state.get('phase')!='qa':
                    result.update(status='repair_running' if state.get('inflight') or state.get('status') in {'ready','running'} else 'repair_blocked',
                        reason=state.get('reason') or 'The reviewed engineer repair and frozen checks are in progress. Native verification and independent QA have not run.')
                    return result
                result.update(status='verification',reason=self.gate(state),can_prepare_verification=state.get('status')=='blocked')
                registered=self._record('registered.json')
                if registered and registered.get('candidate')==state['expected_fingerprint']:
                    result.update(status='registered',can_prepare_verification=False,registered=registered)
                    from delivery.host_verification import HostVerification
                    if not result.get('reason') or HostVerification(self.work).view().get('can_continue'):
                        result.update(ready_for_qa=True,reason='Automatic GUI verification passed for this exact candidate. Review the saved results, then explicitly send this version to independent QA. No additional verification run is needed.')
                else:
                    review=self._record('verification-review.json')
                    if review:
                        current=self._current_verification(state,state['expected_fingerprint'],digest(review))
                        result.update(status='verification_review',can_prepare_verification=False,can_register_verification=True,
                            verification_review=dict(current,review_hash=digest(current)))
                return result
            binding=self._current(state);limits=self.work.effective_limits(state)
            result.update(status='repair_review',reason=binding['boundary'])
            if limits==binding['prepared_limits']:
                records=state.get('extensions',[])
                if records and records[-1]['approval'] is None:
                    self.capacity_pending(state);self.work._assert_extension_artifacts(records[-1]);proposal=records[-1]['proposal']
                    fresh=(proposal['checkpoint']==self.work._extension_checkpoint(state) and proposal['events_digest']==digest(state['events'][:-1])
                        and state['events'][-1].get('event')=='extension.proposed')
                    result.update(can_approve_capacity=fresh,extension_hash=self.work.extension_digest(state),status='capacity_review')
                else:result.update(can_prepare_capacity=True,status='capacity_needed')
            else:
                self._approved(state,binding);result['can_request_repair']=True
        except (WorkError,OSError,ValueError,TypeError,KeyError) as error:result['reason']=str(error)
        return result
