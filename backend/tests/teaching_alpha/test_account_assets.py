"""Dedicated account build isolation and filesystem refusal checks, without a DB."""
from types import SimpleNamespace
from unittest.mock import patch

from django.test import Client, override_settings
import pytest

from teaching_alpha import account_views


@pytest.fixture
def account_assets(tmp_path):
    root = tmp_path / 'account'
    root.mkdir()
    (root / 'assets').mkdir()
    (root / 'index.html').write_text('<html>synthetic account build</html>')
    with override_settings(ROOT_URLCONF='teaching_alpha.account_urls', ACCOUNT_ALPHA_ENABLED=True,
                           ALPHA_PROGRESS_STORE='postgres', ALLOWED_HOSTS=['127.0.0.1'],
                           MIDDLEWARE=['teaching_alpha.views.AlphaBoundary']):
        with patch.object(account_views, '_ACCOUNT_BUILD', root), patch.object(
                account_views, 'connection', SimpleNamespace(vendor='postgresql')):
            yield Client(HTTP_HOST='127.0.0.1:5175'), root


def test_account_page_has_same_no_store_boundary_and_excludes_anonymous_api(account_assets):
    client, _ = account_assets
    response = client.get('/')
    assert response.status_code == 200
    assert b'synthetic account build' in response.content
    assert response['Cache-Control'] == 'no-store'
    assert "frame-ancestors 'none'" in response['Content-Security-Policy']
    assert client.get('/api/alpha/state').status_code == 404
    assert client.get('/', HTTP_HOST='localhost:5175').status_code == 403


def test_account_assets_never_serve_links_other_builds_or_arbitrary_names(account_assets, tmp_path):
    client, root = account_assets
    outside = tmp_path / 'outside.js'
    outside.write_text('private fixture')
    name = 'index-12345678.js'
    (root / 'assets' / name).symlink_to(outside)
    assert client.get('/assets/' + name).status_code == 404
    (root / 'assets' / name).unlink()
    (root / 'assets' / name).write_text('owned account asset')
    response = client.get('/assets/' + name)
    assert response.status_code == 200 and response.content == b'owned account asset'
    assert client.get('/assets/package.json').status_code == 404
    (root / 'index.html').unlink()
    (root / 'index.html').symlink_to(outside)
    assert client.get('/').status_code == 503


def test_account_asset_routes_remain_disabled_outside_explicit_mode(account_assets):
    client, _ = account_assets
    with override_settings(ACCOUNT_ALPHA_ENABLED=False):
        assert client.get('/').status_code == 404
        assert client.get('/assets/index-12345678.js').status_code == 404
