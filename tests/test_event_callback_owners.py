# -*- coding: utf-8 -*-
"""事件回调的 owner 槽位隔离，以及订阅方注册 / 注销必须成对。

回归背景：
    ``_event_handlers`` 曾以 ``(event, context)`` 为键、值为单个 callback，所以
    同一个事件 + 同一个 context 上只能存在一个订阅方：

    * ``page.listen`` 与 ``page.capture`` 都订阅
      ``('network.responseCompleted', tab_id)``，后 start 的会静默顶掉前一个，
      任一方 ``stop()`` 还会把对方的回调一起注销；
    * 浏览器级代理认证与 ``page.intercept.start(phases=['authRequired'])`` 都
      订阅 ``('network.authRequired', None)``，开启拦截会打断带密码代理的认证；
    * ``set_prompt_handler()`` 与 ``prompt_login()`` 同理。

    另外 ``EventTracker.start()`` 注册的是全局回调，``stop()`` 却调用
    ``remove_callback``（键里带 context_id），回调永远注销不掉。
"""

import threading

import pytest

import ruyipage._base.driver as driver_module

from ruyipage._base.driver import BrowserBiDiDriver, ContextDriver
from ruyipage._units.events import EventTracker


def _bare_driver():
    """不连浏览器的 BrowserBiDiDriver，只装事件分发需要的字段。"""
    driver = object.__new__(BrowserBiDiDriver)
    driver._event_handlers = {}
    driver._immediate_event_handlers = {}
    driver._handlers_lock = threading.Lock()
    driver._event_queue = driver_module.Queue()
    driver._is_running = False
    return driver


def _drain(driver, item, timeout=5):
    """把一个事件走一遍真实的事件线程循环，再停掉线程。

    用一枚哨兵事件判断前一个事件已被处理完：队列是 FIFO 且只有一个消费者，
    所以哨兵的回调跑完就说明 ``item`` 的所有回调也跑完了，不需要 sleep。
    """
    done = threading.Event()
    driver.set_callback("__drain__", lambda _p: done.set(), owner="__drain__")

    driver._is_running = True
    thread = threading.Thread(target=driver._handle_event_loop, daemon=True)
    thread.start()
    try:
        driver._event_queue.put(item)
        driver._event_queue.put(("__drain__", None, {}))
        assert done.wait(timeout=timeout), "事件没有被处理"
    finally:
        driver._is_running = False
        driver._event_queue.put(None)
        thread.join(timeout=timeout)
        assert not thread.is_alive(), "事件线程没有退出"
        driver.remove_callback("__drain__", owner="__drain__")


# ---------------------------------------------------------------------------
# 注册表层面
# ---------------------------------------------------------------------------

def test_different_owners_get_separate_slots():
    driver = _bare_driver()

    driver.set_callback("network.responseCompleted", lambda p: None,
                        context="ctx-1", owner="listen")
    driver.set_callback("network.responseCompleted", lambda p: None,
                        context="ctx-1", owner="capture")

    assert len(driver._event_handlers) == 2
    assert ("network.responseCompleted", "ctx-1", "listen") in driver._event_handlers
    assert ("network.responseCompleted", "ctx-1", "capture") in driver._event_handlers


def test_same_owner_still_replaces_its_own_slot():
    """同一个 owner 重复注册仍然是覆盖，不会无限堆积。"""
    driver = _bare_driver()
    first, second = (lambda p: None), (lambda p: None)

    driver.set_callback("log.entryAdded", first, owner="console")
    driver.set_callback("log.entryAdded", second, owner="console")

    assert len(driver._event_handlers) == 1
    assert driver._event_handlers[("log.entryAdded", None, "console")] is second


def test_remove_callback_only_detaches_the_matching_owner():
    driver = _bare_driver()
    kept = lambda p: None  # noqa: E731

    driver.set_callback("network.fetchError", lambda p: None,
                        context="ctx-1", owner="capture")
    driver.set_callback("network.fetchError", kept, context="ctx-1",
                        owner="listen")

    driver.remove_callback("network.fetchError", context="ctx-1",
                           owner="capture")

    assert driver._event_handlers == {
        ("network.fetchError", "ctx-1", "listen"): kept
    }


def test_owner_slots_are_independent_across_immediate_and_queued():
    driver = _bare_driver()

    driver.set_callback("browsingContext.userPromptOpened", lambda p: None,
                        context="tab-1", immediate=True, owner="prompt_handler")
    driver.set_callback("browsingContext.userPromptOpened", lambda p: None,
                        context="tab-1", immediate=True, owner="prompt_login")

    assert len(driver._immediate_event_handlers) == 2
    assert driver._event_handlers == {}

    driver.remove_callback("browsingContext.userPromptOpened", context="tab-1",
                           immediate=True, owner="prompt_login")
    assert list(driver._immediate_event_handlers) == [
        ("browsingContext.userPromptOpened", "tab-1", "prompt_handler")
    ]


# ---------------------------------------------------------------------------
# 真实分发循环
# ---------------------------------------------------------------------------

def test_both_owners_receive_the_same_event():
    """page.listen 与 page.capture 必须能同时拿到同一个事件。"""
    driver = _bare_driver()
    seen = []

    driver.set_callback("network.responseCompleted",
                        lambda p: seen.append(("listen", p["i"])),
                        context="ctx-1", owner="listen")
    driver.set_callback("network.responseCompleted",
                        lambda p: seen.append(("capture", p["i"])),
                        context="ctx-1", owner="capture")

    _drain(driver, ("network.responseCompleted", "ctx-1", {"i": 1}))

    assert sorted(seen) == [("capture", 1), ("listen", 1)]


def test_global_and_context_scoped_owners_both_fire():
    """intercept 用全局 slot，capture 用 context slot，两者互不影响。"""
    driver = _bare_driver()
    seen = []

    driver.set_callback("network.authRequired",
                        lambda p: seen.append("proxy_auth"),
                        context=None, owner="proxy_auth")
    driver.set_callback("network.authRequired",
                        lambda p: seen.append("intercept"),
                        context=None, owner="intercept")

    _drain(driver, ("network.authRequired", "ctx-9", {}))

    assert sorted(seen) == ["intercept", "proxy_auth"]


def test_one_owner_raising_does_not_starve_the_others():
    driver = _bare_driver()
    seen = []

    def boom(_params):
        raise RuntimeError("handler exploded")

    driver.set_callback("network.fetchError", boom, owner="capture")
    driver.set_callback("network.fetchError", lambda p: seen.append("listen"),
                        owner="listen")

    _drain(driver, ("network.fetchError", None, {}))

    assert seen == ["listen"]


# ---------------------------------------------------------------------------
# ContextDriver 转发
# ---------------------------------------------------------------------------

def test_context_driver_forwards_owner_on_both_scopes():
    driver = _bare_driver()
    ctx = ContextDriver(driver, "ctx-7")

    ctx.set_callback("browsingContext.load", lambda p: None, owner="navigation")
    ctx.set_global_callback("log.entryAdded", lambda p: None, owner="console")

    assert ("browsingContext.load", "ctx-7", "navigation") in driver._event_handlers
    assert ("log.entryAdded", None, "console") in driver._event_handlers

    ctx.remove_callback("browsingContext.load", owner="navigation")
    ctx.remove_global_callback("log.entryAdded", owner="console")
    assert driver._event_handlers == {}


def test_context_driver_remove_callback_cannot_detach_a_global_slot():
    """remove_callback 带 context_id，取不到全局 slot —— events.py 的老 bug。"""
    driver = _bare_driver()
    ctx = ContextDriver(driver, "ctx-7")

    ctx.set_global_callback("browsingContext.load", lambda p: None,
                            owner="events")
    ctx.remove_callback("browsingContext.load", owner="events")

    assert ("browsingContext.load", None, "events") in driver._event_handlers


# ---------------------------------------------------------------------------
# EventTracker.stop() 真的注销
# ---------------------------------------------------------------------------

class _FakeOwner(object):
    def __init__(self, driver, tab_id="tab-1"):
        self._driver = driver
        self.tab_id = tab_id


@pytest.fixture
def tracker(monkeypatch):
    driver = _bare_driver()
    ctx = ContextDriver(driver, "tab-1")
    ctx._browser_driver = driver

    import ruyipage._units.events as events_module

    monkeypatch.setattr(
        events_module.bidi_session, "subscribe",
        lambda *a, **k: {"subscription": "sub-1"},
    )
    monkeypatch.setattr(
        events_module.bidi_session, "unsubscribe", lambda *a, **k: None
    )
    return EventTracker(_FakeOwner(ctx)), driver


def test_event_tracker_stop_detaches_its_callbacks(tracker):
    event_tracker, driver = tracker

    assert event_tracker.start(["browsingContext.contextCreated"]) is True
    assert ("browsingContext.contextCreated", None, "events") in (
        driver._event_handlers
    )

    event_tracker.stop()

    assert driver._event_handlers == {}
    assert event_tracker.listening is False


def test_event_tracker_restart_does_not_leak_slots(tracker):
    event_tracker, driver = tracker

    for _ in range(3):
        event_tracker.start(["browsingContext.contextCreated",
                             "browsingContext.load"])
        assert len(driver._event_handlers) == 2

    event_tracker.stop()
    assert driver._event_handlers == {}
