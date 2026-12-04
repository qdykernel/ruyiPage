# -*- coding: utf-8 -*-
"""@@ 多属性定位器的解析，重点是 XPath 取值的引号处理。

回归背景：
    ``_parse_multi_attr`` 把 ``parts`` 解析了两遍 —— CSS 分支过了
    ``_css_escape_value``，XPath 分支却把取值裸插进 ``"..."``。于是任何含
    双引号的取值都会生成语法错误的 XPath（``@title="say "hi""``），
    ``locateNodes`` 直接报 invalid selector。
"""

from lxml import etree

import pytest

from ruyipage._functions.locator import parse_locator


def _xpath_of(locator):
    parsed = parse_locator(locator)
    assert parsed["type"] == "xpath", parsed
    return parsed["value"]


# ---------------------------------------------------------------------------
# 形态
# ---------------------------------------------------------------------------

def test_multi_attr_without_text_stays_css():
    assert parse_locator("@@class=btn@@id=main") == {
        "type": "css",
        "value": "[class='btn'][id='main']",
    }


def test_multi_attr_with_text_switches_to_xpath():
    assert _xpath_of("@@text()=hello@@class=btn") == (
        '//*[contains(text(), "hello") and @class="btn"]'
    )


def test_bare_attribute_presence_is_kept_in_both_forms():
    assert parse_locator("@@class=btn@@disabled")["value"] == (
        "[class='btn'][disabled]"
    )
    assert _xpath_of("@@text()=a@@disabled") == (
        '//*[contains(text(), "a") and @disabled]'
    )


def test_condition_order_follows_the_locator():
    assert _xpath_of("@@class=btn@@text()=go") == (
        '//*[@class="btn" and contains(text(), "go")]'
    )


# ---------------------------------------------------------------------------
# 引号
# ---------------------------------------------------------------------------

QUOTED_VALUES = [
    'say "hi"',
    "it's fine",
    'it\'s "x"',
    '""',
    '"leading',
    'trailing"',
]


@pytest.mark.parametrize("value", QUOTED_VALUES)
def test_quoted_attribute_values_produce_valid_xpath(value):
    """不管取值里有什么引号，XPath 必须能被编译。"""
    xpath = _xpath_of("@@title={}@@text()=ok".format(value))
    etree.XPath(xpath)  # 语法错误会在这里抛 XPathSyntaxError


@pytest.mark.parametrize("value", QUOTED_VALUES)
def test_quoted_text_values_produce_valid_xpath(value):
    xpath = _xpath_of("@@text()={}@@class=btn".format(value))
    etree.XPath(xpath)


@pytest.mark.parametrize("value", QUOTED_VALUES)
def test_quoted_values_match_the_intended_element(value):
    """编译通过还不够，必须真的只选中目标元素。"""
    doc = etree.Element("ul")
    target = etree.SubElement(doc, "li", title=value)
    target.text = "ok"
    decoy = etree.SubElement(doc, "li", title="other")
    decoy.text = "ok"

    xpath = _xpath_of("@@title={}@@text()=ok".format(value))
    found = doc.xpath(xpath)

    assert found == [target], xpath


def test_double_quote_only_value_uses_single_quotes():
    assert _xpath_of('@@title=say "hi"@@text()=ok') == (
        '//*[@title=\'say "hi"\' and contains(text(), "ok")]'
    )


def test_mixed_quote_value_falls_back_to_concat():
    """XPath 1.0 字符串字面量没有转义语法，只能 concat。"""
    xpath = _xpath_of('@@title=it\'s "x"@@text()=ok')
    assert "concat(" in xpath
    etree.XPath(xpath)
