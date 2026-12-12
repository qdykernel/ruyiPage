# -*- coding: utf-8 -*-
"""run_js 的 expression / function 判定，以及行为可视化 JS 模板。

回归背景：
    1. ``_run_js`` 的自动判定只看 ``script.startswith("return ")``，所以一段
       多语句脚本（``const x = 1; ... return x;``）会被当成表达式发给
       ``script.evaluate``，直接以 "SyntaxError: return not in function" 失败。
       文档里的最小复现脚本正好是这个形状。
    2. ``FirefoxElement.input(by_js=True)`` 的行为可视化模板用 ``str.format``
       渲染一段满是字面量花括号的 JS，每次都抛 ``ValueError``，又被外层
       ``except Exception: pass`` 吞掉 —— 可视化永久静默失效。
"""

from types import SimpleNamespace

import pytest

from ruyipage._elements.firefox_element import FirefoxElement
from ruyipage._pages.firefox_base import FirefoxBase


class _ScriptRecorder:
    """记录 script.* 命令，返回一个合法的 undefined 结果。"""

    def __init__(self):
        self.calls = []

    def run(self, method, params=None, **kwargs):
        self.calls.append((method, params or {}))
        return {"type": "success", "result": {"type": "undefined"},
                "realm": "realm-1"}

    @property
    def methods(self):
        return [method for method, _params in self.calls]


def _bare_page():
    recorder = _ScriptRecorder()
    page = FirefoxBase.__new__(FirefoxBase)
    page._context_id = "ctx-1"
    page._driver = SimpleNamespace(_browser_driver=recorder)
    return page, recorder


# ---------------------------------------------------------------------------
# run_js routing
# ---------------------------------------------------------------------------

EXPRESSIONS = [
    "document.title",
    "navigator.userAgent",
    "1 + 1",
    "window.innerHeight + window.scrollY >= 2",
]

FUNCTION_BODIES = [
    # the canonical multi-statement probe script
    "const c = document.createElement('canvas');\nreturn c.width;",
    # leading blank line, as in a triple-quoted literal
    "\nconst x = 1;\nreturn x;\n",
    # historical single-statement form
    "return document.title",
    # indented return inside a body
    "let total = 0;\nfor (const n of [1, 2]) {\n    total += n;\n}\nreturn total;",
]


@pytest.mark.parametrize("script", EXPRESSIONS)
def test_plain_expressions_still_use_script_evaluate(script):
    page, recorder = _bare_page()
    page.run_js(script)
    assert recorder.methods == ["script.evaluate"]
    assert recorder.calls[0][1]["expression"] == script


@pytest.mark.parametrize("script", FUNCTION_BODIES)
def test_statement_bodies_use_call_function(script):
    """任何处于语句位置的 return 都说明这是函数体。"""
    page, recorder = _bare_page()
    page.run_js(script)

    assert recorder.methods == ["script.callFunction"]
    declaration = recorder.calls[0][1]["functionDeclaration"]
    assert declaration.startswith("function(){")
    assert "return" in declaration


def test_commented_out_return_is_still_an_expression():
    page, recorder = _bare_page()
    page.run_js("// return 1\ndocument.title")
    assert recorder.methods == ["script.evaluate"]


def test_as_expr_override_still_wins():
    page, recorder = _bare_page()
    page.run_js("const x = 1;\nreturn x;", as_expr=True)
    assert recorder.methods == ["script.evaluate"]

    page, recorder = _bare_page()
    page.run_js("document.title", as_expr=False)
    assert recorder.methods == ["script.callFunction"]


def test_args_force_call_function():
    page, recorder = _bare_page()
    page.run_js("(el) => el.value", "x")
    assert recorder.methods == ["script.callFunction"]


def test_arrow_function_declaration_is_passed_through_unwrapped():
    page, recorder = _bare_page()
    page.run_js("(el) => {\n    return el.value;\n}", "x")
    declaration = recorder.calls[0][1]["functionDeclaration"]
    assert declaration.startswith("(el) =>")


# ---------------------------------------------------------------------------
# action-visual template
# ---------------------------------------------------------------------------

class _VisualOwner:
    """最小 page 替身：开启 action_visual，记录 run_js。"""

    def __init__(self):
        self.scripts = []
        self._context_id = "ctx-1"
        self._browser = SimpleNamespace(
            options=SimpleNamespace(action_visual_enabled=True)
        )

    def run_js(self, script, *args, **kwargs):
        self.scripts.append(script)
        return None


def _visual_element(owner, monkeypatch):
    """location / size 是类上的 property，必须在类层面替换。"""
    monkeypatch.setattr(
        FirefoxElement, "location",
        property(lambda self: {"x": 12, "y": 34}),
    )
    monkeypatch.setattr(
        FirefoxElement, "size",
        property(lambda self: {"width": 100, "height": 20}),
    )

    element = FirefoxElement.__new__(FirefoxElement)
    element._owner = owner
    element._shared_id = "shared-1"
    element._handle = None
    element._node_info = {"localName": "input"}
    element._locator_info = None
    element._safe_calls = []
    element._get_center = lambda: {"x": 62, "y": 44}
    element._run_safe = lambda script, *a: element._safe_calls.append(script)
    return element


def test_by_js_input_emits_the_action_visual_script(monkeypatch):
    """模板必须真的渲染出来：旧实现在这里抛 ValueError 并被静默吞掉。"""
    monkeypatch.setattr(FirefoxElement, "tag", property(lambda self: "input"))
    monkeypatch.setattr(FirefoxElement, "attr", lambda self, name: "text")

    owner = _VisualOwner()
    element = _visual_element(owner, monkeypatch)

    element.input("hello", by_js=True)

    assert len(owner.scripts) == 1, "行为可视化脚本没有发出"
    script = owner.scripts[0]
    assert "window.__ruyiAV.moves([[62,44]])" in script
    assert "window.__ruyiAV.click(62,44,0)" in script
    assert '"width": 100' in script or '"width":100' in script
    assert "input[js]" in script
    # 花括号必须是字面量，不能残留未渲染的占位符
    assert "{x}" not in script and "{rect}" not in script
    assert script.startswith("if(window.__ruyiAV){")
    assert script.endswith("}")
    # 值仍然通过 JS 写入
    assert any("el.value = text" in call for call in element._safe_calls)


def test_by_js_input_skips_visual_when_disabled(monkeypatch):
    monkeypatch.setattr(FirefoxElement, "tag", property(lambda self: "input"))
    monkeypatch.setattr(FirefoxElement, "attr", lambda self, name: "text")

    owner = _VisualOwner()
    owner._browser.options.action_visual_enabled = False
    element = _visual_element(owner, monkeypatch)

    element.input("hello", by_js=True)

    assert owner.scripts == []
    assert any("el.value = text" in call for call in element._safe_calls)


# ---------------------------------------------------------------------------
# IIFE / 函数表达式必须留在 evaluate 路径
# ---------------------------------------------------------------------------
# 回归背景：StorageManager.items() 用的是一段多行 IIFE
# ``(() => { ... return items; })()``。把它按「含顶层 return」判成函数体交给
# script.callFunction，内核求值拿到的是*结果对象*而不是函数，再 .apply() 就会
# 报 "(intermediate value)().apply is not a function"。

IIFE_SCRIPTS = [
    # StorageManager.items() 的真实形状
    "(() => {\n"
    "    const items = {};\n"
    "    for (let i = 0; i < localStorage.length; i++) {\n"
    "        const key = localStorage.key(i);\n"
    "        items[key] = localStorage.getItem(key);\n"
    "    }\n"
    "    return items;\n"
    "})()",
    # async IIFE
    "(async () => {\n    return await Promise.resolve(1);\n})()",
    # 传统 function 形式的 IIFE
    "(function () {\n    return document.title;\n})()",
]


@pytest.mark.parametrize("script", IIFE_SCRIPTS)
def test_multiline_iife_stays_on_evaluate(script):
    page, recorder = _bare_page()
    page.run_js(script)

    assert recorder.methods == ["script.evaluate"]
    assert recorder.calls[0][1]["expression"] == script


def test_multiline_function_expression_stays_on_evaluate():
    """无参调用时，函数表达式的历史行为是求值（返回函数对象），保持不变。"""
    page, recorder = _bare_page()
    page.run_js("(el) => {\n    return el.value;\n}")
    assert recorder.methods == ["script.evaluate"]


def test_named_function_declaration_is_treated_as_a_body():
    """``function foo(){}`` 是声明（语句），所以整段是函数体，必须包装后调用。

    回归背景：诊断脚本常写成「先定义 helper，再计算，最后 return」。这种脚本以
    ``function`` 开头，但它不是表达式 —— 发给 script.evaluate 会直接报
    "SyntaxError: return not in function"。
    """
    page, recorder = _bare_page()
    page.run_js("function helper() {\n    return 1;\n}")
    assert recorder.methods == ["script.callFunction"]


def test_helper_declaration_then_toplevel_return_is_called():
    page, recorder = _bare_page()
    page.run_js(
        "function fnv(b) {\n"
        "    return b.length;\n"
        "}\n"
        "const d = [1, 2, 3];\n"
        "return {hash: fnv(d)};"
    )
    assert recorder.methods == ["script.callFunction"]
    decl = recorder.calls[0][1]["functionDeclaration"]
    assert decl.startswith("function(){")
    assert "fnv" in decl


def test_async_named_declaration_is_also_a_body():
    page, recorder = _bare_page()
    page.run_js("async function go() {\n    return 1;\n}\nreturn go();")
    assert recorder.methods == ["script.callFunction"]


def test_anonymous_function_expression_stays_on_evaluate():
    """匿名函数表达式本身就是表达式，保持历史行为。"""
    page, recorder = _bare_page()
    page.run_js("function () {\n    return 1;\n}")
    assert recorder.methods == ["script.evaluate"]


def test_bare_body_is_unaffected_by_the_iife_guard():
    """收窄只针对以 ( / function 开头的脚本，裸语句体仍然走 callFunction。"""
    page, recorder = _bare_page()
    page.run_js("const x = (() => 1)();\nreturn x;")
    assert recorder.methods == ["script.callFunction"]
    assert recorder.calls[0][1]["functionDeclaration"].startswith("function(){")
