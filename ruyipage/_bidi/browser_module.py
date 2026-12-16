# -*- coding: utf-8 -*-
"""BiDi browser 模块命令"""

import os


def close(driver):
    """关闭浏览器"""
    return driver.run("browser.close")


def create_user_context(
    driver, accept_insecure_certs=None, proxy=None, unhandled_prompt_behavior=None
):
    """创建用户上下文（类似容器标签页）。

    Returns:
        dict: 包含 ``userContext`` 字段的结果字典。

    适用场景：
        - 创建隔离的浏览器 user context
        - 在测试中模拟不同容器环境
    """
    params = {}
    if accept_insecure_certs is not None:
        params["acceptInsecureCerts"] = accept_insecure_certs
    if proxy is not None:
        params["proxy"] = proxy
    if unhandled_prompt_behavior is not None:
        params["unhandledPromptBehavior"] = unhandled_prompt_behavior
    if not params:
        return driver.run("browser.createUserContext")
    return driver.run("browser.createUserContext", params)


def get_user_contexts(driver):
    """获取所有用户上下文。

    Returns:
        dict: 包含 ``userContexts`` 列表的结果字典。

    适用场景：
        - 查看当前浏览器已有的 user context
        - 对比创建前后的数量变化
    """
    return driver.run("browser.getUserContexts")


def remove_user_context(driver, user_context):
    """移除用户上下文。

    Args:
        user_context: 目标 user context ID。
            常见值：``browser.createUserContext`` 返回的 ``userContext``。

    Returns:
        dict: BiDi 命令返回结果，通常为空字典。

    适用场景：
        - 清理测试中临时创建的 user context
        - 验证 user context 生命周期管理
    """
    return driver.run("browser.removeUserContext", {"userContext": user_context})


def get_client_windows(driver):
    """获取所有浏览器窗口信息。

    Returns:
        dict: 包含 ``clientWindows`` 列表的结果字典。

    适用场景：
        - 查询当前窗口状态、尺寸、位置
        - 多窗口环境下枚举全部 client window
    """
    return driver.run("browser.getClientWindows")


def set_client_window_state(
    driver, client_window, state="normal", width=None, height=None, x=None, y=None
):
    """设置窗口状态（W3C WebDriver BiDi 标准命令）。

    Args:
        client_window: 窗口 ID。
            常见值：``browser.getClientWindows`` 返回的 ``clientWindow``。
        state: 目标窗口状态。
            常见值：``'normal'``、``'minimized'``、``'maximized'``、``'fullscreen'``。
        width: 目标窗口宽度。
            单位：像素。常见值：``1280``、``1440``。
        height: 目标窗口高度。
            单位：像素。常见值：``720``、``900``。
        x: 目标窗口横坐标。
            单位：屏幕像素。常见值：``0``、``100``。
        y: 目标窗口纵坐标。
            单位：屏幕像素。常见值：``0``、``80``。

    Returns:
        dict: 更新后的 ``ClientWindowInfo``。

    适用场景：
        - 验证窗口状态切换
        - 设置窗口大小与位置
    """
    states = {"normal", "minimized", "maximized", "fullscreen"}
    if state not in states:
        raise ValueError("state must be normal, minimized, maximized, or fullscreen")
    geometry = (width, height, x, y)
    if state != "normal" and any(value is not None for value in geometry):
        raise ValueError("window geometry is only valid when state is normal")

    params = {"clientWindow": client_window, "state": state}
    if width is not None:
        params["width"] = width
    if height is not None:
        params["height"] = height
    if x is not None:
        params["x"] = x
    if y is not None:
        params["y"] = y
    return driver.run("browser.setClientWindowState", params)


def set_download_behavior(
    driver, behavior="allow", download_path=None, contexts=None, user_contexts=None
):
    """设置下载行为。

    Args:
        behavior: 下载策略字符串。
            常见值：``'allow'`` 允许下载、``'deny'`` 拒绝下载、
            ``'allowAndOpen'`` 允许并尝试打开。
        download_path: 下载目录路径。
            单位：文件系统路径字符串。
            常见值：绝对路径，例如 ``'E:/ruyipage/examples/downloads'``。
            当 ``behavior='allow'`` 时通常配合使用。
        contexts: 旧参数。当前 ``browser.setDownloadBehavior`` 不支持按
            browsingContext 设置下载目录，请省略或改用 ``user_contexts``。
        user_contexts: 受影响的 user context ID 列表。
            常见值：Firefox 容器标签页 ID 列表。与 ``contexts`` 互斥。

    Returns:
        dict: BiDi 命令返回结果，通常为空字典。

    适用场景：
        - 示例中切换 allow / deny 下载策略
        - 针对默认浏览器行为或特定 user context 施加下载策略
    """
    if contexts is not None:
        raise ValueError(
            "browser.setDownloadBehavior 不支持 contexts，请省略或使用 user_contexts"
        )

    params = {}

    behavior_text = None if behavior is None else str(behavior).strip()
    if behavior_text is None:
        download_behavior = None
    elif behavior_text in ("allow", "allowAndOpen", "allowed"):
        if not download_path:
            raise ValueError("download_path is required when behavior is allow")
        download_behavior = {"type": "allowed"}
        if download_path:
            destination_folder = os.path.normpath(
                os.path.abspath(os.path.expanduser(os.fspath(download_path)))
            )
            os.makedirs(destination_folder, exist_ok=True)
            download_behavior["destinationFolder"] = destination_folder
    elif behavior_text in ("deny", "denied"):
        download_behavior = {"type": "denied"}
    else:
        raise ValueError("behavior 必须是 'allow'、'allowAndOpen' 或 'deny'")

    params["downloadBehavior"] = download_behavior

    if user_contexts:
        params["userContexts"] = (
            user_contexts if isinstance(user_contexts, list) else [user_contexts]
        )
    return driver.run("browser.setDownloadBehavior", params)


def _file_dialog_paths(paths):
    if paths is None:
        raise ValueError("paths is required when behavior is 'accept'")
    items = [paths] if isinstance(paths, (str, os.PathLike)) else paths
    if not isinstance(items, (list, tuple)):
        raise TypeError("paths must be a path or a list of paths")
    values = []
    for item in items:
        value = os.fspath(item) if isinstance(item, os.PathLike) else item
        if not isinstance(value, str):
            raise TypeError("paths must contain str or os.PathLike items")
        if not value:
            raise ValueError("paths must not contain empty strings")
        values.append(value)
    if not values:
        raise ValueError("paths must not be empty")
    return values


def _user_context_list(user_contexts):
    if isinstance(user_contexts, str):
        values = [user_contexts]
    else:
        try:
            values = list(user_contexts)
        except TypeError:
            raise TypeError(
                "user_contexts must be a string or an iterable of strings"
            ) from None
    if not values:
        raise ValueError("user_contexts must not be empty")
    if not all(isinstance(value, str) and value for value in values):
        raise ValueError("user_contexts must contain non-empty strings")
    return values


def set_file_dialog_behavior(driver, behavior, paths=None, user_contexts=None):
    """预设文件选择框的处理方式（browser.setFileDialogBehavior）。

    配置后，页面再打开 ``<input type="file">``、``showOpenFilePicker()``、
    ``showSaveFilePicker()`` 或 ``showDirectoryPicker()`` 时不会弹出系统对话框，
    而是按这里的设置直接选中文件或取消。优先级高于 ``unhandledPromptBehavior``
    里的 ``file`` 和 ``default`` 项。

    Args:
        behavior: ``'accept'`` 自动选中 ``paths``；``'dismiss'`` 直接取消；
            ``None`` 清除配置，恢复默认处理。
        paths: ``behavior='accept'`` 时必填，单个路径或路径列表，原样交给浏览器解释。
            规范不规定路径格式，浏览器可能只认绝对路径（浏览器在本机时，高层入口
            ``page.browser_tools`` 会先补全相对路径）。路径不存在、类型不符
            （例如给目录选择框传文件），或给单选框传多个路径时，
            浏览器会静默取消对话框，不会报错。
        user_contexts: 只对这些 user context 生效；``None`` 表示全局。
            不接受 browsingContext。

    Returns:
        dict: BiDi 命令返回结果，通常为空字典。

    Raises:
        BiDiError: 浏览器未实现时为 ``unknown command``；
            不支持该配置或不支持按 user context 设置时为 ``unsupported operation``。
    """
    if behavior == "accept":
        file_dialog_behavior = {"type": "accept", "paths": _file_dialog_paths(paths)}
    elif behavior in ("dismiss", None):
        if paths is not None:
            raise ValueError("paths is only valid when behavior is 'accept'")
        file_dialog_behavior = None if behavior is None else {"type": "dismiss"}
    else:
        raise ValueError("behavior must be 'accept', 'dismiss' or None")

    params = {"fileDialogBehavior": file_dialog_behavior}
    if user_contexts is not None:
        params["userContexts"] = _user_context_list(user_contexts)
    return driver.run("browser.setFileDialogBehavior", params)
