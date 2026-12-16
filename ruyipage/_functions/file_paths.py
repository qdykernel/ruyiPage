# -*- coding: utf-8 -*-
"""本地文件路径 → 浏览器能接受的路径。

浏览器按自己所在系统的规则解析路径，和 Python 的宽容程度不一样。Windows 版
Firefox（``nsLocalFile::InitWithPath``）只认带盘符或 UNC 的路径，并且**拒绝
任何带正斜杠的路径**——而 ``C:/data/a.png`` 在 Python 里是完全正常的写法。
所以交给浏览器之前要先转成所在系统的原生写法。

浏览器在远程机器上时不能这么做：本机的工作目录、盘符对它都没有意义，只能
原样发送，由调用方自己给出远程机器上的绝对路径。
"""

import os


def to_browser_path(path, local=True):
    """把一个路径转成浏览器能接受的形式。

    Args:
        path: 文件路径，``str`` 或 ``os.PathLike``。
        local: 浏览器是否和当前进程在同一台机器上。``False`` 时原样返回。

    Returns:
        ``local=True`` 时返回本机原生绝对路径（展开 ``~``、补全盘符、
        Windows 上把 ``/`` 换成 ``\\``）；否则原样返回。无法识别的值原样返回，
        交给下层报错。
    """
    if not local:
        return path
    text = os.fspath(path) if isinstance(path, os.PathLike) else path
    if not isinstance(text, str) or not text:
        return path
    return os.path.abspath(os.path.expanduser(text))


def to_browser_paths(paths, local=True):
    """``to_browser_path`` 的列表版本。

    接受任意可迭代对象（列表、元组、集合、生成器），逐个规范化后返回列表；
    单个路径（``str`` / ``os.PathLike``）按单元素处理，返回其本身而非列表。
    """
    if isinstance(paths, (str, os.PathLike)) or paths is None:
        return to_browser_path(paths, local)
    try:
        items = list(paths)
    except TypeError:
        return to_browser_path(paths, local)  # 不可迭代，交给下层报错
    return [to_browser_path(item, local) for item in items]
