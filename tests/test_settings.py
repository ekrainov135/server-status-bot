"""Tests for `app.settings`: nothing at import time, clear errors on bad env."""

import importlib

import pytest

from app import settings


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for name in ('BOT_TOKEN', 'ALLOWED_CHATS', 'ADMINS'):
        monkeypatch.delenv(name, raising=False)


def test_importing_reads_no_environment(monkeypatch):
    monkeypatch.setenv('ALLOWED_CHATS', 'not-a-number')

    importlib.reload(settings)  # must not raise


def test_token_and_chats_are_read(monkeypatch):
    monkeypatch.setenv('BOT_TOKEN', ' tok ')
    monkeypatch.setenv('ALLOWED_CHATS', '-100123, 42,')

    loaded = settings.load_settings(env_file=None)

    assert loaded.token == 'tok' and loaded.allowed_chats == {-100123, 42}


def test_admins_is_a_fallback_for_allowed_chats(monkeypatch):
    monkeypatch.setenv('BOT_TOKEN', 'tok')
    monkeypatch.setenv('ADMINS', '7')

    assert settings.load_settings(env_file=None).allowed_chats == {7}


def test_missing_token_is_a_clear_error(monkeypatch):
    monkeypatch.setenv('ALLOWED_CHATS', '1')

    with pytest.raises(RuntimeError, match='BOT_TOKEN'):
        settings.load_settings(env_file=None)


@pytest.mark.parametrize('raw', ['', ' , '])
def test_no_chats_is_a_clear_error(monkeypatch, raw):
    monkeypatch.setenv('BOT_TOKEN', 'tok')
    monkeypatch.setenv('ALLOWED_CHATS', raw)

    with pytest.raises(RuntimeError, match='empty'):
        settings.load_settings(env_file=None)


def test_malformed_chats_name_the_variable(monkeypatch):
    monkeypatch.setenv('BOT_TOKEN', 'tok')
    monkeypatch.setenv('ALLOWED_CHATS', '1,abc')

    with pytest.raises(RuntimeError, match='ALLOWED_CHATS'):
        settings.load_settings(env_file=None)
