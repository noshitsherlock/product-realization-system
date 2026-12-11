"""Explicit, candidate-bound amendment; original scope and reports stay immutable."""
from __future__ import annotations

import copy
import re
from delivery.project_setup import _directory, _json
from delivery.work import WorkError, atomic_json, digest, now

ORIGINAL = 'AC-09. Complete the participant flow at 320 px using labeled native controls with visible keyboard focus and no horizontal scrolling. At 1440 px, the Forefront-themed host display keeps the QR, join link, and progress counts readable, including from the intended viewing distance during the projector check.'
REVISED = ORIGINAL.replace(', including from the intended viewing distance during the projector check.', '.')
EVENT = 'On the intended event display/projector, at the intended viewing distance, verify QR, configured join link and progress counts are readable. Record actual display, distance, visual reference, observation, operator and tested version/environment.'


def actor_name(actor):
    if not isinstance(actor, str) or not actor.strip() or len(actor) > 120 or any(ord(c) < 32 or ord(c) == 127 for c in actor):
        raise WorkError('Name the operator using bounded text without control characters.')
    return actor.strip()


class SoftwareCompletion:
    def __init__(self, work):
        self.work = work
        self.directory = work.directory / 'software-completion'

    def _base(self, state):
        from delivery.review_preview import review_interface
        from delivery.qa_dispositions import QADispositions
        if review_interface(self.work.target, self.work.run_id) != 'jul-quiz-v1':
            raise WorkError('Software completion amendment supports the Jul-quiz Python profile only.')
        self.work._assert_source(state)
        scope = QADispositions(self.work)._scope(state)
        criteria = state['proposal']['acceptance_criteria']
        if criteria.count(ORIGINAL) != 1:
            raise WorkError('The exact original AC-09 is required; other scope changes need separate approval.')
        from delivery.host_verification import HostVerification
        host = HostVerification(self.work)
        recipe = host._recipe()
        journal = _json(host.directory / 'journal.json')
        if journal.get('status') != 'passed' or not journal.get('receipt_hash'):
            raise WorkError('Current passing technical verification is required before amendment review.')
        return {'target': str(self.work.target), 'run_id': self.work.run_id,
                'candidate': state['expected_fingerprint'], 'definition_digest': state['definition_digest'],
                'original_scope_hash': scope, 'proposal_digest': digest(state['proposal']),
                'verification_recipe_hash': recipe['recipe_hash'], 'verification_receipt_hash': journal['receipt_hash'],
                'checks_digest': digest({'checks': state['definition']['checks'], 'network': state['definition'].get('check_network', 'none')}),
                'original_criterion': ORIGINAL, 'revised_criterion': REVISED, 'event_item': EVENT,
                'delegation': 'Local software acceptance only after independent QA passes every revised criterion and all current technical and phone evidence is valid. Event readiness remains separate.'}

    def approved(self, state=None):
        state = state or self.work.load()
        marker = state.get('software_completion_amendment')
        if not marker:
            return None
        base = self._base(state)
        _directory(self.directory)
        saved = _json(self.directory / 'approved.json')
        binding = saved.get('binding') or {}
        if (saved.get('hash') != digest(binding) or saved['hash'] != marker
                or {k: binding.get(k) for k in base} != base or actor_name(binding.get('actor')) != binding.get('actor')
                or not any(e.get('event') == 'software_completion.approved' and e.get('detail') == {'amendment_hash': marker, 'candidate': base['candidate'], 'actor': binding['actor']} for e in state['events'])):
            raise WorkError('Software completion amendment changed or no longer matches current source and scope.')
        return dict(binding, amendment_hash=marker)

    def criteria(self, state):
        original = list(state['proposal']['acceptance_criteria'])
        return [REVISED if c == ORIGINAL else c for c in original] if self.approved(state) else original

    def review(self, candidate, actor):
        with self.work.locked():
            state = self.work.load()
            if (state.get('status') != 'blocked' or state.get('phase') != 'qa'
                    or state.get('inflight') or state.get('acceptance') or state.get('closure') or state.get('software_completion_amendment')):
                raise WorkError('Review amendment only for a stopped unaccepted candidate without an approved amendment.')
            binding = dict(self._base(state), actor=actor_name(actor))
            if candidate != binding['candidate']:
                raise WorkError('Review the exact current candidate.')
            _directory(self.directory, create=True)
            review_hash = digest(binding)
            if not (self.directory / ('review-' + review_hash + '.json')).exists() and len(list(self.directory.glob('review-*.json'))) >= 128:
                raise WorkError('Amendment review history reached its bound.')
            atomic_json(self.directory / ('review-' + review_hash + '.json'), {'binding': binding, 'hash': review_hash})
            return dict(binding, review_hash=review_hash)

    def approve(self, review_hash, candidate, actor):
        with self.work.locked():
            state = self.work.load()
            if (state.get('status') != 'blocked' or state.get('phase') != 'qa'
                    or state.get('inflight') or state.get('acceptance') or state.get('closure') or state.get('software_completion_amendment')):
                raise WorkError('Amendment approval is unavailable or already recorded.')
            if not isinstance(review_hash, str) or not re.fullmatch('[a-f0-9]{64}', review_hash):
                raise WorkError('Review the exact amendment before approval.')
            base = dict(self._base(state), actor=actor_name(actor))
            _directory(self.directory)
            saved = _json(self.directory / ('review-' + review_hash + '.json'))
            if candidate != base['candidate'] or saved != {'binding': base, 'hash': digest(base)} or review_hash != digest(base):
                raise WorkError('Amendment review is stale or belongs to another actor, source or configuration.')
            binding = dict(base, review_hash=review_hash, approved_at=now())
            amendment_hash = digest(binding)
            atomic_json(self.directory / 'approved.json', {'binding': binding, 'hash': amendment_hash})
            state['software_completion_amendment'] = amendment_hash
            self.work.save(state, 'software_completion.approved', {'amendment_hash': amendment_hash, 'candidate': candidate, 'actor': base['actor']})
            return self.view()

    def view(self):
        result = {'supported': False, 'status': 'unavailable', 'software_status': 'pending', 'event_status': 'pending',
                  'reason': None, 'can_review': False, 'can_approve': False, 'review': None, 'approved': False, 'history': []}
        try:
            state = self.work.load()
            base = self._base(state)
            amendment = self.approved(state)
            available = state.get('status') == 'blocked' and state.get('phase') == 'qa' and not state.get('inflight') and not state.get('acceptance') and not state.get('closure')
            result.update(supported=True, candidate=base['candidate'], original_criterion=ORIGINAL, revised_criterion=REVISED,
                          event_item=EVENT, can_review=available and not amendment, approved=bool(amendment), amendment=amendment,
                          status='approved' if amendment else 'review_required',
                          software_status='complete' if state.get('acceptance') else 'pending')
            if self.directory.exists():
                _directory(self.directory)
                reviews = []
                for path in sorted(self.directory.glob('review-*.json')):
                    saved = _json(path)
                    b = saved.get('binding') or {}
                    if saved.get('hash') != digest(b):
                        raise WorkError('Saved amendment review changed.')
                    if all(b.get(k) == v for k, v in base.items()):
                        reviews.append(dict(b, review_hash=saved['hash']))
                if reviews:
                    result['review'] = reviews[-1]
                    result['can_approve'] = available and not amendment
                result['history'] = [amendment] if amendment else []
            if amendment:
                from delivery.checks_history import ChecksHistory
                checks = ChecksHistory(self.work).view()
                event = next((c for c in checks.get('checks', []) if c['id'] == 'event-projector'), {})
                result['event_status'] = event.get('status', 'pending')
        except (WorkError, OSError, ValueError, KeyError) as error:
            result.update(reason=str(error), can_review=False, can_approve=False)
        return result
