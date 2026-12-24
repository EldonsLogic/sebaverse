"""Opt-in authenticated Models GET: no inference or spending-ledger mutation."""
from http.client import HTTPSConnection
import os
import socket
import ssl

from .authentication import _verified_context


def check_access(*, enabled=False, key_reader=None, connection_type=None):
    if enabled is not True:
        return {'status': 'dry_run', 'mode': 'access_check'}
    try:
        key = os.environ.get('ANTHROPIC_API_KEY') if key_reader is None else key_reader()
        if type(key) is not str or not 16 <= len(key) <= 512 or any(
            not '!' <= character <= '~' for character in key
        ):
            raise ValueError('Invalid credential')
    except Exception:
        return {'status': 'failed', 'reason': 'credential_unavailable'}
    connection = response = None
    try:
        connect = HTTPSConnection if connection_type is None else connection_type
        connection = connect('api.anthropic.com', timeout=10, context=_verified_context())
        connection.request('GET', '/v1/models?limit=1', headers={
            'x-api-key': key, 'anthropic-version': '2023-06-01', 'Accept': 'application/json',
        })
        response = connection.getresponse()
        code = response.status
        if type(code) is not int or not 100 <= code <= 599:
            return {'status': 'failed', 'reason': 'invalid_http_status'}
        # Never read or expose model records, account metadata or error bodies.
        return {'status': 'passed' if code == 200 else 'failed',
                'mode': 'access_check', 'http_status': code}
    except ssl.SSLCertVerificationError:
        reason = 'tls_certificate_failed'
    except ssl.SSLError:
        reason = 'tls_failed'
    except socket.gaierror:
        reason = 'dns_failed'
    except TimeoutError:
        reason = 'connection_timeout'
    except Exception:
        reason = 'connection_failed'
    finally:
        for resource in (response, connection):
            try:
                if resource is not None:
                    resource.close()
            except Exception:
                pass
    return {'status': 'failed', 'mode': 'access_check', 'reason': reason}
