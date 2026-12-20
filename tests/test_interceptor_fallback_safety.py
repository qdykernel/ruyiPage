# -*- coding: utf-8 -*-
"""Unit tests for interceptor/capture/listener fallback fetch safety."""

from unittest.mock import patch

import pytest

from ruyipage._functions.settings import Settings
from ruyipage._units.capture import CapturePacket
from ruyipage._units.interceptor import InterceptedRequest, Interceptor
from ruyipage._units.listener import DataPacket


class _DummyOwner:
    def __init__(self, result="body-ok"):
        self.calls = []
        self._result = result

    def run_js(self, script, *args, **kwargs):
        self.calls.append((script, args, kwargs))
        return self._result


class _EmptyCollector:
    def get(self, request_id, data_type="response"):
        raise RuntimeError("empty")


def _make_req(interceptor, url, req_id="req-1", response_collector=None):
    req = InterceptedRequest(
        params={"request": {"request": req_id, "url": url, "method": "GET"}},
        driver=None,
        response_collector=response_collector,
    )
    req._interceptor = interceptor
    return req


@pytest.mark.fast
def test_get_response_body_without_collector_returns_none_without_replay():
    owner = _DummyOwner()
    interceptor = Interceptor(owner)
    req = _make_req(
        interceptor,
        "http://127.0.0.1:8793/api/displays",
        response_collector=None,
    )

    assert req.get_response_body(timeout=0.05) is None
    assert owner.calls == []


@pytest.mark.fast
def test_fallback_fetch_blocks_recursive_reentrancy_on_same_url():
    url = "http://127.0.0.1:8793/api/slow"
    owner = _DummyOwner()
    interceptor = Interceptor(owner)

    req_outer = _make_req(interceptor, url, req_id="req-1", response_collector=_EmptyCollector())
    req_inner = _make_req(interceptor, url, req_id="req-2", response_collector=_EmptyCollector())

    reentrant_result = []

    def _reentrant_run_js(script, *args, **kwargs):
        owner.calls.append((script, args, kwargs))
        reentrant_result.append(req_inner._fallback_fetch_body())
        return "outer-body"

    owner.run_js = _reentrant_run_js

    assert req_outer.get_response_body(timeout=0.0) == "outer-body"
    assert reentrant_result == [None]
    assert len(owner.calls) == 1
    assert owner.calls[0][2].get("sandbox") == Settings.internal_js_sandbox
    assert url not in interceptor._fallback_inflight_urls


@pytest.mark.fast
def test_settings_can_disable_fallback_fetch_across_units():
    owner = _DummyOwner()
    interceptor = Interceptor(owner)
    req = _make_req(interceptor, "http://127.0.0.1:8793/a", response_collector=_EmptyCollector())
    cap = CapturePacket(
        request={"request": "req-2", "url": "http://127.0.0.1:8793/b", "method": "GET"},
        response={"status": 200, "headers": []},
        response_collector=_EmptyCollector(),
        owner=owner,
    )
    pkt = DataPacket(
        request={"request": "req-3", "url": "http://127.0.0.1:8793/c", "method": "GET"},
        response={"status": 200, "headers": []},
        response_collector=_EmptyCollector(),
        owner=owner,
    )

    with patch.object(Settings, "response_body_fetch_fallback", False):
        assert req.get_response_body(timeout=0.0) is None
        assert cap.get_response_body(timeout=0.0) is None
        assert pkt.get_response_body() is None

    assert owner.calls == []
