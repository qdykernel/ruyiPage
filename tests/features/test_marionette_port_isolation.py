# -*- coding: utf-8 -*-
"""每个实例独立的 Marionette 端口。

Firefox 的 ``marionette.port`` 默认固定是 2828，而且没有命令行开关。多个实例
前后脚启动时会抢同一个端口，抢不到的浏览器自己走 AsyncShutdown 退出，表现为
BiDi 连接随机断开、用例随机失败（单独重跑必过）。
"""

import pytest

import ruyipage._base.browser as browser_module

from ruyipage._base.browser import Firefox
from ruyipage._configs.firefox_options import (
    DEFAULT_RANDOM_PORT_END,
    DEFAULT_RANDOM_PORT_START,
    FirefoxOptions,
)
from ruyipage.errors import BrowserLaunchError


class _StopLaunch(Exception):
    """用来在真正起进程之前停住 _launch_browser。"""


class _FakeSocket:
    """bind() 永远成功：把「端口是否空闲」的判断交给 _RESERVED_PORTS。"""

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def bind(self, address):
        self.address = address


@pytest.fixture(autouse=True)
def _free_ports(monkeypatch):
    monkeypatch.setattr(browser_module.socket, "socket", lambda *a, **k: _FakeSocket())
    Firefox._RESERVED_PORTS.clear()
    Firefox._EXPLICIT_MARIONETTE_PORTS.clear()
    yield
    Firefox._RESERVED_PORTS.clear()
    Firefox._EXPLICIT_MARIONETTE_PORTS.clear()


def _make_browser(options):
    browser = Firefox.__new__(Firefox)
    browser._options = options
    browser._address = options.address
    browser._reserved_port = None
    browser._reserved_marionette_port = None
    browser._marionette_port_is_auto = False
    return browser


def test_each_instance_gets_its_own_marionette_port():
    first = _make_browser(FirefoxOptions())
    second = _make_browser(FirefoxOptions())

    first._assign_marionette_port()
    second._assign_marionette_port()

    assert first._options.marionette_port != second._options.marionette_port
    for browser in (first, second):
        port = browser._options.marionette_port
        assert DEFAULT_RANDOM_PORT_START <= port <= DEFAULT_RANDOM_PORT_END
        assert port in Firefox._RESERVED_PORTS


def test_assigned_port_never_collides_with_the_debugging_port():
    opts = FirefoxOptions().set_port(9222)
    browser = _make_browser(opts)

    browser._assign_marionette_port()

    assert opts.marionette_port != 9222
    # 调试端口只在分配时排除，不能登记进这个没有引用计数的共享集合，
    # 否则本实例退出会把别的实例仍在用的同一端口一并释放掉
    assert 9222 not in Firefox._RESERVED_PORTS


def test_quit_releases_the_marionette_port():
    browser = _make_browser(FirefoxOptions())
    browser._assign_marionette_port()
    port = browser._options.marionette_port

    browser._release_reserved_port()

    assert port not in Firefox._RESERVED_PORTS
    assert browser._reserved_marionette_port is None


def test_restart_rotates_the_auto_assigned_port():
    # 重启时旧端口上可能还挂着没退干净的旧进程
    browser = _make_browser(FirefoxOptions())
    browser._assign_marionette_port()
    first_port = browser._options.marionette_port

    browser._assign_marionette_port()

    assert browser._options.marionette_port != first_port
    assert first_port not in Firefox._RESERVED_PORTS


def test_explicit_port_is_honoured_and_never_rotated():
    opts = FirefoxOptions().set_marionette_port(2900)
    browser = _make_browser(opts)

    browser._assign_marionette_port()
    browser._assign_marionette_port()

    assert opts.marionette_port == 2900
    assert 2900 not in Firefox._RESERVED_PORTS


def test_disabled_marionette_assigns_no_port():
    opts = FirefoxOptions().enable_marionette(False)
    browser = _make_browser(opts)

    browser._assign_marionette_port()

    assert opts.marionette_port is None
    assert Firefox._RESERVED_PORTS == set()


def test_launch_still_proceeds_when_no_port_can_be_found(monkeypatch):
    # 挑不到端口只该退回 Firefox 默认值，不该挡住启动
    opts = FirefoxOptions()
    browser = _make_browser(opts)
    monkeypatch.setattr(
        Firefox,
        "_find_free_port",
        lambda self, start=None, exclude=(): (_ for _ in ()).throw(
            BrowserLaunchError("no ports")
        ),
    )

    browser._assign_marionette_port()

    assert opts.marionette_port is None


def test_port_is_assigned_before_the_profile_is_written(tmp_path, monkeypatch):
    """顺序不变式：端口必须在写 profile 之前定下来。

    反过来的话 user.js 里留下的还是 Firefox 默认的 2828，竞态照旧。
    """
    opts = FirefoxOptions().set_profile(str(tmp_path))
    browser = _make_browser(opts)
    browser._auto_profile = None
    browser._liveness_cache = None
    browser._process = None

    port_when_prefs_written = []
    real_write = opts.write_prefs_to_profile

    def _recording_write():
        port_when_prefs_written.append(opts.marionette_port)
        return real_write()

    monkeypatch.setattr(opts, "write_prefs_to_profile", _recording_write)
    # 写完 prefs 之后就是真正起进程，这里拦在那一步
    monkeypatch.setattr(
        opts, "build_command", lambda: (_ for _ in ()).throw(_StopLaunch())
    )

    with pytest.raises(_StopLaunch):
        browser._launch_browser()

    assert port_when_prefs_written == [opts.marionette_port]
    assert opts.marionette_port is not None
    user_js = (tmp_path / "user.js").read_text(encoding="utf-8")
    assert 'user_pref("marionette.port", {});'.format(opts.marionette_port) in user_js


def test_raw_pref_wins_and_options_follow_it():
    """直接写 pref 的端口才是 Firefox 真正会用的，客户端必须跟着它。"""
    opts = FirefoxOptions()
    opts.set_pref("marionette.port", 3100)
    browser = _make_browser(opts)

    browser._assign_marionette_port()

    assert opts.marionette_port == 3100
    assert 3100 not in Firefox._RESERVED_PORTS


def test_unparsable_raw_pref_falls_back_to_auto_assignment():
    opts = FirefoxOptions()
    opts.set_pref("marionette.port", "not-a-port")
    browser = _make_browser(opts)

    browser._assign_marionette_port()

    assert isinstance(opts.marionette_port, int)
    assert DEFAULT_RANDOM_PORT_START <= opts.marionette_port <= DEFAULT_RANDOM_PORT_END


def test_quitting_one_instance_keeps_a_shared_fixed_debug_port_usable():
    """两个实例用同一个固定调试端口：先退出的那个不能把它从共享集合里释放掉。

    ``_RESERVED_PORTS`` 没有引用计数，一旦把固定端口登记进去，先退出的实例
    会让后续分配把这个端口当成空闲的发出去，撞掉仍在运行的实例。
    """
    first = _make_browser(FirefoxOptions().set_port(9222))
    second = _make_browser(FirefoxOptions().set_port(9222))
    first._assign_marionette_port()
    second._assign_marionette_port()

    first._release_reserved_port()

    third = _make_browser(FirefoxOptions())
    for _ in range(20):
        third._marionette_port_is_auto = False
        third._assign_marionette_port()
        assert third._options.marionette_port != 9222


def test_auto_allocation_avoids_ports_other_instances_pinned_explicitly():
    explicit = _make_browser(FirefoxOptions().set_marionette_port(2900))
    explicit._assign_marionette_port()

    auto = _make_browser(FirefoxOptions())
    for _ in range(20):
        auto._marionette_port_is_auto = False
        auto._assign_marionette_port()
        assert auto._options.marionette_port != 2900
