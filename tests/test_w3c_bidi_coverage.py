import importlib.util
import os
import threading
from pathlib import Path

import pytest

from ruyipage._base.browser import Firefox
from ruyipage._bidi import browsing_context
from ruyipage._units.browser import BrowserManager
from ruyipage._units.contexts import ContextManager, ContextTree
from ruyipage._units.emulation import EmulationManager
from ruyipage._units.events import BidiEvent
from ruyipage.errors import BiDiError


PROJECT_ROOT = Path(__file__).resolve().parents[1]
W3C_DIR = PROJECT_ROOT / "examples" / "w3c_bidi"


def _load_script(name, filename):
    path = W3C_DIR / filename
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


comparison = _load_script("w3c_bidi_comparison", "generate_comparison.py")
extractor = _load_script("w3c_bidi_extractor", "extract_w3c_bidi.py")


class DummyBrowserDriver:
    def __init__(self):
        self.calls = []

    def run(self, method, params=None, **kwargs):
        self.calls.append((method, params, kwargs))
        if method == "browsingContext.startScreencast":
            return {"screencast": "recording-1", "path": "recording.webm"}
        if method == "browsingContext.stopScreencast":
            return {"path": "recording.webm"}
        return {}


class DummyContextDriver:
    def __init__(self, browser_driver):
        self._browser_driver = browser_driver

    def run(self, method, params=None, **kwargs):
        return self._browser_driver.run(method, params, **kwargs)


class DummyOwner:
    def __init__(self):
        browser_driver = DummyBrowserDriver()
        self._driver = DummyContextDriver(browser_driver)
        self._context_id = "context-1"
        self.tab_id = "context-1"


def test_checked_in_w3c_snapshot_matches_expected_revision_shape():
    snapshot = comparison.load_snapshot()

    assert snapshot["schema_version"] == 1
    assert snapshot["scope"] == "core"
    assert snapshot["source"] == extractor.EDITOR_DRAFT_URL
    assert len(snapshot["source_revision"]) == 40
    assert snapshot["total_commands"] == 69
    assert snapshot["total_events"] == 24


def test_all_current_w3c_commands_and_events_are_covered():
    snapshot = comparison.load_snapshot()
    coverage = comparison.build_coverage(snapshot)

    assert coverage["missing_commands"] == set()
    assert coverage["missing_events"] == set()
    assert coverage["generic_events"] is True


def test_checked_in_coverage_report_is_current():
    snapshot = comparison.load_snapshot()
    expected = comparison.render_report(snapshot, comparison.build_coverage(snapshot))
    report = W3C_DIR / "W3C_BIDI_COMPARISON.md"

    assert report.read_text(encoding="utf-8") == expected


def test_extractor_preserves_spec_order_and_groups_modules():
    source = """
#### The session.status Command ####
#### The browsingContext.load Event ####
#### The session.end Command ####
"""
    snapshot = extractor.extract_snapshot(
        source,
        {"source": "fixture", "source_revision": None, "source_date": None},
    )

    assert snapshot["modules"] == ["session", "browsingContext"]
    assert snapshot["commands"] == {
        "session": ["session.status", "session.end"]
    }
    assert snapshot["events"] == {
        "browsingContext": ["browsingContext.load"]
    }


def test_context_manager_exposes_screencast_commands():
    owner = DummyOwner()
    manager = ContextManager(owner)

    started = manager.start_screencast(
        mime_type="video/webm",
        video={"width": 1280, "height": 720, "frameRate": 30},
        audio=True,
    )
    stopped = manager.stop_screencast(started["screencast"])

    assert stopped == {"path": "recording.webm"}
    assert owner._driver._browser_driver.calls == [
        (
            "browsingContext.startScreencast",
            {
                "context": "context-1",
                "mimeType": "video/webm",
                "video": {"width": 1280, "height": 720, "frameRate": 30},
                "audio": True,
            },
            {},
        ),
        (
            "browsingContext.stopScreencast",
            {"screencast": "recording-1"},
            {},
        ),
    ]


def test_context_manager_preserves_unspecified_device_pixel_ratio():
    owner = DummyOwner()

    ContextManager(owner).set_viewport(800, 600)

    assert owner._driver._browser_driver.calls == [
        (
            "browsingContext.setViewport",
            {
                "context": "context-1",
                "viewport": {"width": 800, "height": 600},
            },
            {"timeout": None},
        )
    ]


def test_emulation_manager_exposes_new_editor_draft_commands():
    owner = DummyOwner()
    manager = EmulationManager(owner)

    assert manager.set_media_features(
        {"prefers-color-scheme": "dark", "prefers-reduced-motion": "reduce"}
    )
    assert manager.set_viewport_meta(False)

    assert owner._driver._browser_driver.calls == [
        (
            "emulation.setMediaFeaturesOverride",
            {
                "features": {
                    "prefers-color-scheme": "dark",
                    "prefers-reduced-motion": "reduce",
                },
                "contexts": ["context-1"],
            },
            {},
        ),
        (
            "emulation.setViewportMetaOverride",
            {"viewportMeta": None, "contexts": ["context-1"]},
            {},
        ),
    ]


def test_emulation_manager_accepts_secondary_orientation_without_angle():
    owner = DummyOwner()

    EmulationManager(owner).set_screen_orientation("portrait-secondary")

    assert owner._driver._browser_driver.calls == [
        (
            "emulation.setScreenOrientationOverride",
            {
                "screenOrientation": {
                    "type": "portrait-secondary",
                    "natural": "portrait",
                },
                "contexts": ["context-1"],
            },
            {},
        )
    ]


def test_browser_manager_sets_file_dialog_behavior_with_absolute_paths(tmp_path, monkeypatch):
    owner = DummyOwner()
    monkeypatch.chdir(tmp_path)
    manager = BrowserManager(owner)

    assert manager.set_file_dialog_behavior("accept", ["upload.txt", "/srv/b.txt"]) is True
    assert manager.set_file_dialog_behavior("accept", Path("one.txt"), user_contexts="uc-1") is True
    assert manager.set_file_dialog_behavior("dismiss") is True
    assert manager.set_file_dialog_behavior(None) is True

    assert owner._driver._browser_driver.calls == [
        (
            "browser.setFileDialogBehavior",
            {
                "fileDialogBehavior": {
                    "type": "accept",
                    # 本机浏览器：相对路径按工作目录补全；Windows 上 "/srv" 还会补上盘符。
                    "paths": [
                        os.path.join(str(tmp_path), "upload.txt"),
                        os.path.abspath("/srv/b.txt"),
                    ],
                },
            },
            {},
        ),
        (
            "browser.setFileDialogBehavior",
            {
                "fileDialogBehavior": {
                    "type": "accept",
                    "paths": [os.path.join(str(tmp_path), "one.txt")],
                },
                "userContexts": ["uc-1"],
            },
            {},
        ),
        (
            "browser.setFileDialogBehavior",
            {"fileDialogBehavior": {"type": "dismiss"}},
            {},
        ),
        (
            "browser.setFileDialogBehavior",
            {"fileDialogBehavior": None},
            {},
        ),
    ]


@pytest.mark.skipif(os.name != "nt", reason="Windows path rules")
def test_local_windows_paths_are_made_native_for_firefox(tmp_path, monkeypatch):
    # Windows 版 Firefox 拒绝含 "/" 或没有盘符的路径，本机浏览器要先转成原生路径。
    owner = DummyOwner()
    monkeypatch.chdir(tmp_path)
    drive = os.path.splitdrive(str(tmp_path))[0]

    BrowserManager(owner).set_file_dialog_behavior(
        "accept", ["C:/data/a.png", "/data/b.png", r"\\server\share\c.png"]
    )

    sent = owner._driver._browser_driver.calls[-1][1]["fileDialogBehavior"]["paths"]
    assert sent == [
        r"C:\data\a.png",
        drive + r"\data\b.png",
        r"\\server\share\c.png",
    ]


def test_remote_browser_paths_are_sent_unchanged(tmp_path, monkeypatch):
    # 远程浏览器：本机工作目录对它没有意义，任何系统的路径都不能改写。
    owner = DummyOwner()
    owner.browser = type("RemoteBrowser", (), {"is_local": False})()
    monkeypatch.chdir(tmp_path)
    paths = ["a.png", r"C:\Users\demo\b.png", "C:/x/c.png", "/srv/d.png"]

    assert BrowserManager(owner).set_file_dialog_behavior("accept", paths) is True

    sent = owner._driver._browser_driver.calls[-1][1]["fileDialogBehavior"]["paths"]
    assert sent == paths


@pytest.mark.parametrize(
    "address, local",
    [
        ("127.0.0.1:9222", True),
        ("127.0.1.1:9222", True),
        ("localhost:9222", True),
        ("LOCALHOST:9222", True),
        ("[::1]:9222", True),
        ("192.168.1.20:9222", False),
        ("build-box:9222", False),
        ("[2001:db8::1]:9222", False),
        # 地址异常时按本机处理：ruyiPage 默认在本机启动浏览器
        ("", True),
        (None, True),
    ],
)
def test_browser_is_local_follows_connection_address(address, local):
    browser = Firefox.__new__(Firefox)
    browser._address = address
    assert browser.is_local is local


@pytest.mark.parametrize("is_local", [True, False, None])
def test_browser_manager_defaults_to_local_when_browser_unknown(is_local):
    from ruyipage._units.browser import _browser_is_local

    owner = DummyOwner()
    if is_local is not None:
        owner.browser = type("Browser", (), {"is_local": is_local})()
    # 拿不到 browser 对象（is_local=None 分支）时按本机处理
    assert _browser_is_local(owner) is (True if is_local is None else is_local)


class RaisingDriver:
    def __init__(self, error):
        self.error = error

    def run(self, method, params=None, **kwargs):
        raise BiDiError(self.error, method)


@pytest.mark.parametrize(
    "error, user_contexts, log_text",
    [
        ("unknown command", None, "未实现 browser.setFileDialogBehavior"),
        ("unsupported operation", None, "不支持这种文件选择框设置:"),
        ("unsupported operation", "uc-1", "（按 user context 设置）"),
    ],
)
def test_browser_manager_reports_unsupported_file_dialog_behavior(
    error, user_contexts, log_text, caplog
):
    owner = DummyOwner()
    owner._driver = RaisingDriver(error)

    with caplog.at_level("WARNING", logger="ruyipage"):
        result = BrowserManager(owner).set_file_dialog_behavior(
            "dismiss", user_contexts=user_contexts
        )

    assert result is False
    assert log_text in caplog.text


def test_browser_manager_propagates_other_file_dialog_errors():
    owner = DummyOwner()
    owner._driver = RaisingDriver("no such user context")

    with pytest.raises(BiDiError, match="no such user context"):
        BrowserManager(owner).set_file_dialog_behavior("dismiss", user_contexts="uc-x")


def test_context_info_and_events_expose_top_level_title():
    tree = ContextTree(
        {
            "contexts": [
                {
                    "context": "tab-1",
                    "url": "https://example.com/",
                    "userContext": "default",
                    "title": "Example Domain",
                    "children": [{"context": "frame-1", "url": "about:blank"}],
                }
            ]
        }
    )

    assert tree.contexts[0].title == "Example Domain"
    assert tree.contexts[0].children[0].title is None
    # getTree(maxDepth=0) 返回 "children": null
    limited = ContextTree({"contexts": [{"context": "tab-1", "children": None}]})
    assert limited.contexts[0].children == []
    assert BidiEvent("browsingContext.contextCreated", {"title": ""}).title == ""
    assert BidiEvent("browsingContext.load", {"context": "tab-1"}).title is None


class TitleTab:
    def __init__(self, context, title):
        self.tab_id = context
        self.url = "https://example.com/" + context
        self._title = title
        self.title_reads = 0

    @property
    def title(self):
        self.title_reads += 1
        return self._title


def _browser_with_tree(monkeypatch, contexts, js_titles):
    browser = Firefox.__new__(Firefox)
    browser._driver = object()
    browser._context_ids = []
    browser._context_ids_lock = threading.Lock()
    tabs = {ctx: TitleTab(ctx, title) for ctx, title in js_titles.items()}
    browser._get_or_create_tab = tabs.__getitem__
    monkeypatch.setattr(
        browsing_context, "get_tree", lambda driver, max_depth=0: {"contexts": contexts}
    )
    return browser, tabs


def test_tab_title_lookup_uses_get_tree_titles_without_page_scripts(monkeypatch):
    browser, tabs = _browser_with_tree(
        monkeypatch,
        [
            {"context": "tab-1", "url": "https://example.com/tab-1", "title": "Inbox"},
            {"context": "tab-2", "url": "https://example.com/tab-2", "title": "Settings"},
        ],
        {"tab-1": "stale", "tab-2": "stale"},
    )

    assert browser.get_tabs(title="Inbox") == [tabs["tab-1"]]
    assert browser.get_tab(title="Sett") is tabs["tab-2"]
    assert tabs["tab-1"].title_reads == 0
    assert tabs["tab-2"].title_reads == 0


def test_tab_title_lookup_falls_back_when_get_tree_has_no_title(monkeypatch):
    browser, tabs = _browser_with_tree(
        monkeypatch,
        [
            {"context": "tab-1", "url": "https://example.com/tab-1"},
            {"context": "tab-2", "url": "https://example.com/tab-2"},
        ],
        {"tab-1": "Inbox", "tab-2": "Settings"},
    )

    assert browser.get_tabs(title="Settings") == [tabs["tab-2"]]
    assert browser.get_tab(title="Inbox") is tabs["tab-1"]
    assert tabs["tab-1"].title_reads == 2


class BrokenTitleTab(TitleTab):
    """标题读不出来的标签页：卡在模态框、脚本被断点暂停、或已经崩掉。"""

    @property
    def title(self):
        self.title_reads += 1
        raise RuntimeError("tab is not responding")


def test_tab_lookup_skips_tabs_whose_title_cannot_be_read(monkeypatch):
    browser, tabs = _browser_with_tree(
        monkeypatch,
        [
            {"context": "tab-1", "url": "https://example.com/tab-1"},
            {"context": "tab-2", "url": "https://example.com/tab-2"},
        ],
        {"tab-1": "stuck", "tab-2": "Inbox"},
    )
    tabs["tab-1"] = BrokenTitleTab("tab-1", "stuck")
    browser._get_or_create_tab = tabs.__getitem__

    # 一个坏标签页不该让整次查找失败，后面的还要继续找
    assert browser.get_tab(title="Inbox") is tabs["tab-2"]
    assert browser.get_tabs(title="Inbox") == [tabs["tab-2"]]
    assert tabs["tab-1"].title_reads == 2


def test_tab_lookup_skips_tabs_whose_url_cannot_be_read(monkeypatch):
    browser, tabs = _browser_with_tree(
        monkeypatch,
        [{"context": "tab-1"}, {"context": "tab-2"}],
        {"tab-1": "a", "tab-2": "b"},
    )

    class BrokenUrlTab:
        def __init__(self, context, title):
            self.tab_id = context
            self.title = title

        @property
        def url(self):
            raise RuntimeError("tab is not responding")

    tabs["tab-1"] = BrokenUrlTab("tab-1", "a")
    browser._get_or_create_tab = tabs.__getitem__

    assert browser.get_tabs(url="tab-2") == [tabs["tab-2"]]
    assert browser.get_tab(url="tab-2") is tabs["tab-2"]


def test_tab_lookup_returns_nothing_when_every_tab_is_unreadable(monkeypatch):
    browser, tabs = _browser_with_tree(
        monkeypatch, [{"context": "tab-1"}], {"tab-1": "x"}
    )
    tabs["tab-1"] = BrokenTitleTab("tab-1", "x")
    browser._get_or_create_tab = tabs.__getitem__

    assert browser.get_tab(title="anything") is None
    assert browser.get_tabs(title="anything") == []


def test_tab_lookup_still_raises_when_the_browser_is_gone(monkeypatch):
    """浏览器整体断开必须抛出，不能被「跳过坏标签页」的逻辑吞成 None。

    吞掉的话，调用方拿到 None 后才在远离真因的地方炸（AttributeError），
    轮询等待标签页的脚本则会对着一个死浏览器空转。
    """
    from ruyipage.errors import ContextLostError, PageDisconnectedError

    for error in (PageDisconnectedError("连接已断开"), ContextLostError("no such frame")):
        browser, tabs = _browser_with_tree(
            monkeypatch, [{"context": "tab-1"}], {"tab-1": "x"}
        )

        class DeadTab:
            tab_id = "tab-1"

            @property
            def title(self):
                raise error

            @property
            def url(self):
                raise error

        browser._get_or_create_tab = lambda ctx_id: DeadTab()

        with pytest.raises(type(error)):
            browser.get_tab(title="anything")
        with pytest.raises(type(error)):
            browser.get_tabs(url="anything")


def test_to_browser_paths_normalizes_any_iterable():
    from ruyipage._functions.file_paths import to_browser_paths

    # 集合和生成器以前会被整个当成「单个路径」原样返回
    assert to_browser_paths({"a.png"}, True) == [os.path.abspath("a.png")]
    assert to_browser_paths((p for p in ["a.png", "b.png"]), True) == [
        os.path.abspath("a.png"),
        os.path.abspath("b.png"),
    ]
    # 单个路径仍返回其本身，不包装成列表
    assert to_browser_paths("a.png", True) == os.path.abspath("a.png")
    # 远程浏览器一律原样返回
    assert to_browser_paths({"a.png"}, False) == ["a.png"]
