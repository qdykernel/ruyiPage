# -*- coding: utf-8 -*-
"""多实例并发启动的回归测试（需要真实 Firefox）。

Firefox 的 ``marionette.port`` 默认固定是 2828。强制共用该端口时，同一台机器上
连续启动 5 个实例只有 2 个存活，其余报 ``PageDisconnectedError``——抢不到端口的
浏览器自己退出了。每实例独立端口后 5/5 全部存活。
"""

import pytest

from ruyipage import FirefoxPage


@pytest.mark.browser
def test_concurrent_instances_stay_alive_with_separate_ports(opts_factory):
    """连续启动多个实例：端口互不相同，而且都还能用。

    对照组（强制共用 2828）在同一台机器上 5 个实例只剩 2 个存活，其余报
    ``PageDisconnectedError``——抢不到端口的浏览器自己退出了。
    """
    pages = []
    try:
        for _ in range(3):
            page = FirefoxPage(opts_factory(headless=True))
            pages.append(page)

        ports = [p.browser.options.marionette_port for p in pages]
        assert len(set(ports)) == len(ports), "实例之间必须使用不同的 Marionette 端口"
        assert 2828 not in ports

        # 后启动的实例不该把先启动的挤掉
        for index, page in enumerate(pages):
            page.get("data:text/html,<title>t{}</title>".format(index))
            assert page.run_js("return 1 + 1") == 2
    finally:
        for page in pages:
            try:
                page.quit()
            except Exception:
                pass
