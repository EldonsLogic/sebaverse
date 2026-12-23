"""Allowlisted synthetic test diagnostics; never include exception text or data."""
STAGES = ('preflight', 'browser_launch', 'browser_registration', 'restart', 'browser_journey', 'cleanup')
GENERAL_REASONS = ('assertion_or_protocol', 'io_failure', 'internal_failure', 'process_timeout',
                   'ipc_timeout', 'ipc_closed', 'ipc_malformed', 'ipc_oversized',
                   'process_registration', 'restart_failed', 'cleanup_failed')
# Shared wire vocabulary is independently tested against the Node launcher's export.
NODE_REASONS = ('input', 'executable', 'launch', 'process_info', 'ready_ack', 'checkpoint_ack',
                'result', 'cleanup', 'timeout', 'cancelled', 'journey_fixture', 'journey_hint',
                'journey_checkpoint', 'journey_summary', 'journey_owner', 'journey_cleanup',
                'journey_timeout', 'journey_cancelled',
                'journey_summary_first_answer', 'journey_summary_practice_open', 'journey_summary_source_hidden', 'journey_summary_source_denial', 'journey_summary_state_unchanged', 'journey_summary_practice_answer', 'journey_summary_render', 'journey_summary_logout', 'journey_summary_relogin',
                'journey_summary_response', 'journey_summary_payload', 'journey_summary_dom_wait', 'journey_summary_support', 'journey_summary_dom_first', 'journey_summary_dom_practice', 'journey_summary_relogin_support', 'journey_summary_relogin_dom_first', 'journey_summary_relogin_dom_practice')
NODE_REASONS += tuple(
    f'journey_{operation}_{kind}'
    for operation in ('open', 'source', 'hint', 'practice', 'summary')
    for kind in ('click', 'missing', 'status', 'type', 'body', 'size', 'json')
)
NODE_REASONS += ('journey_hint_login', 'journey_hint_open', 'journey_hint_source', 'journey_hint_continue', 'journey_hint_dom_wait', 'journey_hint_payload', 'journey_hint_dom', 'journey_practice_dom_wait')
REASONS = GENERAL_REASONS + tuple('node_' + reason for reason in NODE_REASONS)


class Diagnostic(ValueError):
    def __init__(self, reason, *, cleanup_failed=False):
        self.reason = reason if reason in REASONS else 'internal_failure'
        self.cleanup_failed = cleanup_failed is True
        super().__init__('bounded test diagnostic')


def line(stage, reason):
    if stage not in STAGES or reason not in REASONS:
        return None
    return f'combined_account_case:{stage}:{reason}'


def accepted_line(value):
    if type(value) is not str:
        return None
    fields = value.split(':')
    if len(fields) != 3 or fields[0] != 'combined_account_case':
        return None
    return line(fields[1], fields[2])


def failure_details(stderr):
    if type(stderr) is not str:
        return ''
    accepted = [value for raw in stderr.splitlines() if (value := accepted_line(raw))]
    return '/' + '|'.join(value.split(':', 1)[1] for value in accepted[-3:]) if accepted else ''
