"""Explicit normal PR merge/ready reviews. No source, budget or approval edits."""
from __future__ import annotations

import contextlib
import copy
import datetime as dt
import fcntl
import json
import os
import re
import secrets

from delivery.github_handoff import GitHubCLI, field
from delivery.pr_readiness import PRReadiness, QUERY, normalize, connection, text
from delivery.project_setup import _directory, _read
from delivery.work import WorkError, atomic_json, digest, now

OBSERVE_QUERY = QUERY.replace('FactoryPullRequestReadiness', 'FactoryPullRequestMergeReview').replace(
    'viewer { databaseId login }', 'viewer { databaseId login name }').replace(
    'databaseId nameWithOwner\n    pullRequest', 'databaseId nameWithOwner viewerPermission isPrivate mergeCommitAllowed\n    pullRequest', 1).replace(
    'number url state merged isDraft', '''id number url state merged isDraft viewerCanUpdate mergedAt
      mergedBy { login }
      mergeCommit { oid author { name email } parents(first: 2) { totalCount nodes { oid } } }
      autoMergeRequest { enabledAt } mergeQueue { __typename }
      baseRef { name target { oid } branchProtectionRule {
        requiresApprovingReviews requiresStatusChecks requiresStrictStatusChecks requiresLinearHistory lockBranch
      } }''', 1)

MERGE_MUTATION = '''mutation FactoryReviewedMerge($input: MergePullRequestInput!) {
  operation: mergePullRequest(input: $input) { clientMutationId pullRequest { id } }
}'''
READY_MUTATION = '''mutation FactoryReviewedReady($input: MarkPullRequestReadyForReviewInput!) {
  operation: markPullRequestReadyForReview(input: $input) { clientMutationId pullRequest { id } }
}'''
POLICY_FIELDS = ('requiresApprovingReviews', 'requiresStatusChecks', 'requiresStrictStatusChecks', 'requiresLinearHistory', 'lockBranch')
EFFECTS = [
    'Mark ready and merge are separate exact reviews and explicit actions. Neither accepts source, publishes a branch or deploys anything.',
    'Merge uses only the normal MERGE method and the reviewed author email. No admin bypass, auto-merge, squash, rebase or branch deletion is requested.',
    'The merge head is atomically guarded by expectedHeadOid. The base is rechecked just before dispatch but may advance; actual merge parents are recorded.',
    'Mark ready has no atomic head guard in GitHub. Identity/head/base are checked immediately before and observed afterward; a changed version needs attention.',
    'GitHub repository rules remain authoritative. Missing, failing, pending or known blocking observations cannot be treated as passing checks.',
    'Local source and coordinator state stay unchanged. Updating the local project remains a separate reviewed action.',
    'An uncertain response is never automatically retried. Explicit reconciliation reads GitHub and records what is observed.',
]


class PRMergeCLI(GitHubCLI):
    def observe(self, repository, number):
        owner, name = repository.split('/')
        return self._api('graphql', payload={'query': OBSERVE_QUERY, 'variables': {'owner': owner, 'name': name, 'number': number}})

    def perform(self, operation, node_id, expected_head, email, mutation_id):
        inputs = {'pullRequestId': node_id, 'clientMutationId': mutation_id}
        if operation == 'merge':
            inputs.update(expectedHeadOid=expected_head, mergeMethod='MERGE', authorEmail=email)
        elif operation != 'ready':
            raise WorkError('Unsupported reviewed PR operation.')
        return self._api('graphql', payload={'query': MERGE_MUTATION if operation == 'merge' else READY_MUTATION,
                                             'variables': {'input': inputs}})


class PRMerge:
    def __init__(self, work, adapter=None):
        self.work = work
        self.adapter = adapter if adapter is not None else PRMergeCLI()
        self.directory = work.directory / 'pr-merge'

    @contextlib.contextmanager
    def locked(self):
        _directory(self.directory, create=True)
        fd = os.open(self.directory / '.lock', os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, 'w') as stream:
            try: fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as error: raise WorkError('Another PR decision is still being recorded.') from error
            try: yield
            finally: fcntl.flock(stream, fcntl.LOCK_UN)

    def record(self, name):
        path = self.directory / name
        if not path.exists() and not path.is_symlink(): return None
        _directory(path.parent)
        if path.is_symlink(): raise WorkError('Unsafe PR decision metadata.')
        wrapper = json.loads(_read(path, 1024 * 1024))
        value = wrapper.get('value')
        if not isinstance(value, dict) or wrapper.get('hash') != digest(value):
            raise WorkError('The saved PR decision changed; inspect it before continuing.')
        return value

    def save(self, name, value):
        _directory(self.directory, create=True)
        previous = self.record(name)
        if previous is not None:
            history = self.directory / 'history'; _directory(history, create=True)
            path = history / (name.removesuffix('.json') + '-' + digest(previous) + '.json')
            if path.is_symlink(): raise WorkError('Unsafe PR decision history.')
            if not path.exists(): atomic_json(path, {'value': previous, 'hash': digest(previous)})
        atomic_json(self.directory / name, {'value': value, 'hash': digest(value)})

    def binding(self): return PRReadiness(self.work)._binding()

    def observe(self, binding):
        raw = self.adapter.observe(binding['upstream'], binding['number'])
        if raw.get('errors'): raise WorkError('GitHub returned partial data. Open the PR to inspect missing permissions or observations.')
        snapshot = normalize(raw, binding, {})
        if not snapshot.get('observed'): raise WorkError('GitHub could not confirm the exact recorded PR identity.')
        repository = raw['data']['repository']; pr = repository['pullRequest']; viewer = raw['data']['viewer']
        node_id = text(pr.get('id'), 200)
        if pr['headRefOid'] != binding['commit']:
            raise WorkError('The PR head differs from this accepted publication. Review the matching accepted version instead.')
        if type(pr.get('viewerCanUpdate')) is not bool or repository.get('viewerPermission') not in {'READ','TRIAGE','WRITE','MAINTAIN','ADMIN'}:
            raise WorkError('GitHub account permissions are not fully observed.')
        if type(repository.get('mergeCommitAllowed')) is not bool:
            raise WorkError('The repository normal-merge setting is not observed.')
        if type(repository.get('isPrivate')) is not bool:
            raise WorkError('The repository visibility is not observed.')
        base = pr.get('baseRef')
        if (not isinstance(base, dict) or base.get('name') != binding['base_ref']
                or (pr['state']=='OPEN' and base.get('target', {}).get('oid') != pr['baseRefOid']) or 'branchProtectionRule' not in base):
            raise WorkError('The current base branch or its known protection settings are not observed.')
        rule = base['branchProtectionRule']
        if rule is not None and (not isinstance(rule, dict) or any(type(rule.get(key)) is not bool for key in POLICY_FIELDS)):
            raise WorkError('Known branch protection settings are incomplete.')
        if 'autoMergeRequest' not in pr or 'mergeQueue' not in pr:
            raise WorkError('Auto-merge or merge-queue state is not observed.')
        commits = pr.get('commits', {}).get('nodes')
        commit = commits[0].get('commit') if isinstance(commits,list) and len(commits)==1 else None
        if not isinstance(commit,dict) or commit.get('oid') != pr['headRefOid'] or 'statusCheckRollup' not in commit:
            raise WorkError('Current-head check observations are unavailable.')
        checks = copy.deepcopy(snapshot['checks'])
        if commit['statusCheckRollup'] is None:
            checks = {'status':'none','complete':True,'items':[], 'note':'No hosted checks were reported. This is not a CI pass.'}
        issues=[]; review_nodes, complete=connection(pr.get('reviews'),issues,'PR reviews')
        if not complete or len(snapshot['reviews']['items']) != len(review_nodes):
            raise WorkError('PR review observations are incomplete or malformed.')
        reviews = copy.deepcopy(snapshot['reviews'])
        if 'reviewDecision' not in pr: raise WorkError('GitHub review requirements are unavailable.')
        if pr['reviewDecision'] is None and reviews['status'] != 'changes_requested':
            reviews['status']='none';reviews['complete']=True
            reviews['note']='No required approving review was reported; this is not reviewer approval.'
        account=dict(snapshot['account'], name=viewer.get('name') if isinstance(viewer.get('name'),str) else None)
        outcome = None
        if pr['state']=='MERGED':
            outcome={'merged_at':pr.get('mergedAt'), 'merged_by':(pr.get('mergedBy') or {}).get('login'),
                     'merge_commit':pr.get('mergeCommit')}
        return {'node_id':node_id, 'account':account,
                'repository':dict(snapshot['repository'], permission=repository['viewerPermission'], private=repository['isPrivate'], merge_commit_allowed=repository['mergeCommitAllowed']),
                'pr':snapshot['pr'], 'viewer_can_update':pr['viewerCanUpdate'], 'checks':checks,'reviews':reviews,
                'conflicts':snapshot['conflicts'], 'protection':rule,
                'auto_merge':pr['autoMergeRequest'] is not None, 'merge_queue':pr['mergeQueue'] is not None,
                'outcome':outcome}

    @staticmethod
    def eligible(observed, operation):
        pr=observed['pr']
        if pr['state']!='open': raise WorkError('This PR is no longer open. Check its recorded outcome on GitHub.')
        if observed['auto_merge'] or observed['merge_queue']:
            raise WorkError('This PR has auto-merge or merge-queue state. Inspect it on GitHub; this action cannot bypass that workflow.')
        if operation=='ready':
            if not pr['draft']: raise WorkError('This PR is already ready for review. Prepare a separate merge review when appropriate.')
            if not observed['viewer_can_update']: raise WorkError('The selected GitHub account cannot mark this PR ready.')
            return
        if pr['draft']: raise WorkError('Mark this draft ready through its separate reviewed action before reviewing a merge.')
        if observed['repository']['permission'] not in {'WRITE','MAINTAIN','ADMIN'}:
            raise WorkError('The selected GitHub account has no observed permission for a normal merge.')
        if not observed['repository']['merge_commit_allowed']:
            raise WorkError('Normal merge commits are disabled. This flow cannot substitute squash or rebase.')
        if observed['conflicts'] != {'status':'clear','merge_state':'CLEAN'}:
            raise WorkError('GitHub mergeability is not clean. Resolve conflicts, pending rules or unknown status on GitHub, then review again.')
        checks,reviews,rule=observed['checks'],observed['reviews'],observed['protection'] or {}
        if not checks['complete'] or checks['status'] not in {'passing','completed','none'}:
            raise WorkError('Current-head checks are missing, pending, failing or unknown. They cannot authorize this merge.')
        if not reviews['complete'] or reviews['status'] not in {'approved','none'}:
            raise WorkError('Required reviews or requested changes remain unresolved or unknown.')
        if rule.get('requiresApprovingReviews') and reviews['status']!='approved':
            raise WorkError('This base branch requires an approving review that is not observed.')
        if rule.get('requiresStatusChecks') and checks['status']=='none':
            raise WorkError('This base branch requires checks, but no current-head checks are observed.')
        if rule.get('requiresLinearHistory') or rule.get('lockBranch'):
            raise WorkError('Known branch protection prevents a normal merge. No bypass will be attempted.')

    def view(self):
        value={'available':False,'status':'not_reviewed','reason':None,'can_review':False,'can_execute':False,'can_reconcile':False,
               'review':None,'receipt':None,'observation':None,'effects':EFFECTS}
        try:
            binding=self.binding(); value.update(available=True, binding=binding, can_review=getattr(self.adapter,'available',True))
            review=self.record('review.json');intent=self.record('intent.json');receipt=self.record('receipt.json')
            observation=self.record('observation.json');value.update(receipt=receipt,observation=observation)
            if review:
                if review['binding']!=binding: raise WorkError('The recorded PR identity changed. A fresh exact review is required.')
                value['review']=dict(review,review_hash=digest(review))
                value.update(status='review',can_execute=value['can_review'] and (not observation or observation['facts']==review['observed']))
            if intent:
                if intent['status'] not in {'complete','reconciled_no_completion'}:
                    if not review or intent['review_hash']!=digest(review): raise WorkError('The recorded PR intent needs inspection before another action.')
                    value.update(status='needs_inspection',reason='The previous request may have completed. Read its GitHub outcome before any further mutation.',can_review=False,can_execute=False,can_reconcile=value['can_review'])
                    value['can_reconcile']=getattr(self.adapter,'available',True)
                elif review and intent['review_hash']==digest(review):
                    value.update(status='completed' if intent['status']=='complete' else 'not_completed',can_execute=False,
                                 reason=None if intent['status']=='complete' else 'The last inspection did not observe completion. Prepare a fresh review before another explicit action.')
            if (receipt and receipt.get('operation')=='merge' and (receipt.get('outcome') or {}).get('state')=='merged'
                    and value.get('status')=='completed'):
                value.update(can_review=False,can_execute=False)
        except (WorkError,OSError,ValueError,TypeError,KeyError,AttributeError) as error:
            value.update(status='unavailable',reason=str(error),can_review=False,can_execute=False,can_reconcile=False)
        return value

    def review(self, email='', operation='merge'):
        if operation not in {'ready','merge'}: raise WorkError('Choose a separate mark-ready or normal-merge review.')
        email=field(email,'merge author email',254,empty=operation=='ready')
        if operation=='merge' and not re.fullmatch(r'[^\s<>@]+@[^\s<>@]+\.[^\s<>@]+',email):
            raise WorkError('Enter the exact author email to associate with this merge; no address is guessed.')
        if operation=='ready' and email: raise WorkError('Mark-ready review does not choose a merge author email.')
        with self.locked():
            intent=self.record('intent.json')
            if intent and intent['status'] not in {'complete','reconciled_no_completion'}: raise WorkError('Reconcile the uncertain previous PR request first.')
            binding=self.binding();facts=self.observe(binding)
            self.save('observation.json',{'at':now(),'facts':facts})
            self.eligible(facts,operation)
            review={'schema_version':1,'binding':binding,'operation':operation,'email':email,'observed':facts,
                    'prepared_at':now(),'review_id':secrets.token_hex(16),'effects':EFFECTS}
            self.save('review.json',review)
        return self.view()

    def _outcome(self, review, observed, *, reconciled=False):
        before=review['observed'];pr=observed['pr']
        if observed['account']!=before['account']: raise WorkError('GitHub account changed while confirming the operation.')
        if review['operation']=='ready':
            if pr['state']!='open' or pr['draft']: raise WorkError('GitHub has not confirmed this reviewed PR ready for review.')
            return {'state':'ready','confirmation':'Observed after reconciliation; original response uncertain.' if reconciled else 'Mutation response and fresh GitHub observation.',
                    'pr':pr,'account':observed['account']}
        outcome=observed.get('outcome') or {};commit=outcome.get('merge_commit') or {};parents=commit.get('parents') or {}
        nodes=parents.get('nodes') or []
        if (pr['state']!='merged' or parents.get('totalCount')!=2 or len(nodes)!=2
                or nodes[1].get('oid')!=before['pr']['head_sha'] or not re.fullmatch(r'[a-f0-9]{40}',str(commit.get('oid') or ''))
                or (commit.get('author') or {}).get('email')!=review['email']
                or outcome.get('merged_by')!=before['account']['login']):
            raise WorkError('GitHub has not confirmed the exact normal merge, reviewed head and requested author attribution. Inspect the observed PR outcome; do not retry blindly.')
        return {'state':'merged','confirmation':'Observed after reconciliation; original response uncertain.' if reconciled else 'Mutation response and fresh GitHub observation.',
                'pr':pr,'account':observed['account'],'merged_at':outcome.get('merged_at'),'merged_by':outcome['merged_by'],
                'merge_commit':commit,'reviewed_base':before['pr']['base_sha'],'base_advanced':nodes[0].get('oid')!=before['pr']['base_sha']}

    def execute(self, review_hash, actor):
        actor=field(actor,'operator name',200)
        with self.locked():
            review=self.record('review.json');intent=self.record('intent.json')
            if not review or digest(review)!=review_hash: raise WorkError('Review the exact saved PR operation before confirming it.')
            if intent and intent.get('review_hash')==review_hash and intent['status']=='complete': return self.view()
            if intent and (intent['status'] not in {'complete','reconciled_no_completion'} or intent.get('review_hash')==review_hash):
                raise WorkError('The previous request needs inspection or a fresh review. It cannot be replayed.')
            if self.binding()!=review['binding']: raise WorkError('The recorded accepted PR changed; prepare a new review.')
            facts=self.observe(review['binding']);self.save('observation.json',{'at':now(),'facts':facts});self.eligible(facts,review['operation'])
            if facts!=review['observed']: raise WorkError('The account, PR head/base, permissions or observations changed. Review the current PR again.')
            mutation_id=secrets.token_hex(16)
            intent={'schema_version':1,'review_hash':review_hash,'operation':review['operation'],'actor':actor,
                    'mutation_id':mutation_id,'status':'pending','started_at':now()}
            self.save('intent.json',intent)
            try:
                response=self.adapter.perform(review['operation'],facts['node_id'],facts['pr']['head_sha'],review['email'],mutation_id)
                result=response.get('data',{}).get('operation') or {}
                if response.get('errors') or result.get('clientMutationId')!=mutation_id or (result.get('pullRequest') or {}).get('id')!=facts['node_id']:
                    raise WorkError('GitHub mutation response was incomplete.')
                observed=self.observe(review['binding']);outcome=self._outcome(review,observed)
                self.save('observation.json',{'at':now(),'facts':observed})
                self.save('receipt.json',dict(schema_version=1,review_hash=review_hash,actor=actor,at=now(),operation=review['operation'],outcome=outcome))
                self.save('intent.json',dict(intent,status='complete',finished_at=now()))
            except Exception as error:
                self.save('intent.json',dict(intent,status='uncertain'))
                raise WorkError('The GitHub outcome needs inspection. Use Check operation outcome; no request will be automatically replayed.') from error
        return self.view()

    def reconcile(self, actor):
        actor=field(actor,'inspection operator',200)
        with self.locked():
            intent=self.record('intent.json');review=self.record('review.json')
            if not intent or intent['status'] in {'complete','reconciled_no_completion'} or not review or intent['review_hash']!=digest(review):
                raise WorkError('No matching uncertain PR operation is available to inspect.')
            if self.binding()!=review['binding']: raise WorkError('The recorded accepted PR identity changed; inspect it on GitHub.')
            observed=self.observe(review['binding']);self.save('observation.json',{'at':now(),'facts':observed})
            pr=observed['pr']
            if (pr['state']=='open' and (review['operation']=='merge' or pr['draft'])):
                if observed['account']!=review['observed']['account']:
                    raise WorkError('The GitHub account changed; inspect the original request on GitHub.')
                self.save('intent.json',dict(intent,status='reconciled_no_completion',reconciled_by=actor,finished_at=now()))
                return self.view()
            outcome=self._outcome(review,observed,reconciled=True)
            self.save('receipt.json',dict(schema_version=1,review_hash=digest(review),actor=actor,at=now(),operation=review['operation'],outcome=outcome))
            self.save('intent.json',dict(intent,status='complete',reconciled_by=actor,finished_at=now()))
        return self.view()
