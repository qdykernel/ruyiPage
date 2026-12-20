# -*- coding: utf-8 -*-
"""全局设置"""

import secrets


class Settings(object):
    """全局配置，类属性直接使用，无需实例化"""

    # 元素未找到时是否抛出异常
    raise_when_ele_not_found = False

    # 点击失败时是否抛出异常
    raise_when_click_failed = False

    # 等待失败时是否抛出异常
    raise_when_wait_failed = False

    # 是否使用单例模式管理标签页对象
    singleton_tab_obj = True

    # BiDi 命令默认超时（秒）
    bidi_timeout = 30

    # 浏览器连接默认超时（秒）
    browser_connect_timeout = 30

    # 元素查找默认超时（秒）
    element_find_timeout = 10

    # 页面加载默认超时（秒）
    page_load_timeout = 30

    # 脚本执行默认超时（秒）
    script_timeout = 30

    # 响应体读取默认超时（秒）
    response_body_timeout = 10

    # DataCollector 未采集到响应体时，是否允许对 GET 请求降级页面 fetch() 重放。
    # 设为 False 可彻底禁止框架隐式重放网络请求（规避风控与重放风险）。
    response_body_fetch_fallback = True

    # 框架内部只读 DOM/几何探测使用的 BiDi 隔离世界（sandbox）名称。
    # 进程启动时生成无特征短随机名，同进程内复用同一隔离世界；设为 None 可回退主世界。
    internal_js_sandbox = secrets.token_hex(4)

    # page.listen 历史缓冲区最大数据包数，超出后丢弃最旧的包。
    # 长时间监听高流量站点时，该上限决定了内存占用的天花板。
    listen_max_packets = 1000

    # ── 诊断与追踪 ──

    # 是否启用 debug trace 记录（默认关闭，零开销）
    trace_enabled = False

    # trace 缓冲区最大条目数
    trace_max_entries = 1000

    # 是否在操作失败时自动收集诊断快照（默认关闭）
    failure_snapshot_enabled = False

    # 诊断快照中 DOM HTML 最大字节数（超出则截断）
    snapshot_dom_max_bytes = 2 * 1024 * 1024  # 2MB

    # 诊断快照中包含的最近网络请求数
    snapshot_recent_requests = 30
