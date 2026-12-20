# -*- coding: utf-8 -*-
"""Unit tests verifying internal DOM/geometry probes run in BiDi sandbox."""

from unittest.mock import patch

import pytest

from ruyipage._elements.firefox_element import FirefoxElement
from ruyipage._functions.settings import Settings
from ruyipage._units.rect import TabRect
from ruyipage._units.states import PageStates


class _FakeBrowserDriver:
    pass


class _FakeDriver:
    def __init__(self):
        self._browser_driver = _FakeBrowserDriver()


class _FakeOwner:
    def __init__(self):
        self._driver = _FakeDriver()
        self._context_id = "ctx-1"
        self.run_js_calls = []

    def run_js(self, script, *args, **kwargs):
        self.run_js_calls.append((script, args, kwargs))
        return {"w": 1280, "h": 720, "x": 0, "y": 0}


def _make_element():
    owner = _FakeOwner()
    ele = FirefoxElement(
        owner,
        shared_id="shared-123",
        handle="handle-main-realm",
    )
    return ele, owner


@pytest.mark.fast
def test_internal_element_probe_uses_sandbox_and_omits_realm_handle():
    ele, _ = _make_element()
    recorded = []

    def _fake_call_function(driver, context, func_decl, **kwargs):
        recorded.append((func_decl, kwargs))
        return {"type": "success", "result": {"type": "string", "value": "hello"}}

    with patch(
        "ruyipage._elements.firefox_element.bidi_script.call_function",
        side_effect=_fake_call_function,
    ):
        assert ele.text == "hello"

    assert len(recorded) == 1
    _, kwargs = recorded[0]
    assert kwargs.get("sandbox") == Settings.internal_js_sandbox
    arg0 = kwargs["arguments"][0]
    assert arg0["sharedId"] == "shared-123"
    assert "handle" not in arg0


@pytest.mark.fast
def test_element_property_and_public_run_js_default_to_main_world():
    ele, _ = _make_element()
    recorded = []

    def _fake_call_function(driver, context, func_decl, **kwargs):
        recorded.append((func_decl, kwargs))
        return {"type": "success", "result": {"type": "string", "value": "prop-val"}}

    with patch(
        "ruyipage._elements.firefox_element.bidi_script.call_function",
        side_effect=_fake_call_function,
    ):
        assert ele.property("__customProp") == "prop-val"
        assert ele.run_js("function(){ return this.id; }") == "prop-val"
        assert (
            ele.run_js("function(){ return this.id; }", sandbox="custom_sb")
            == "prop-val"
        )

    assert len(recorded) == 3
    # ele.property -> main world (no sandbox, keeps handle)
    assert "sandbox" not in recorded[0][1]
    assert recorded[0][1]["arguments"][0]["handle"] == "handle-main-realm"
    # ele.run_js default -> main world (sandbox=None, keeps handle)
    assert recorded[1][1].get("sandbox") is None
    assert recorded[1][1]["this"]["handle"] == "handle-main-realm"
    # ele.run_js explicit sandbox -> omits handle
    assert recorded[2][1].get("sandbox") == "custom_sb"
    assert "handle" not in recorded[2][1]["this"]


@pytest.mark.fast
def test_default_internal_sandbox_name_is_neutral_and_non_empty():
    name = Settings.internal_js_sandbox
    assert isinstance(name, str) and len(name) >= 8
    lowered = name.lower()
    assert "ruyipage" not in lowered
    assert "playwright" not in lowered
    assert "selenium" not in lowered


@pytest.mark.fast
def test_tab_rect_and_page_states_use_internal_sandbox():
    owner = _FakeOwner()
    rect = TabRect(owner)
    states = PageStates(owner)

    assert rect.viewport_size == (1280, 720)
    assert rect.scroll_position == (0, 0)
    assert states.is_alive is True

    assert len(owner.run_js_calls) == 3
    for _, _, kwargs in owner.run_js_calls:
        assert kwargs.get("sandbox") == Settings.internal_js_sandbox
