"""``comfy_api.latest.io`` 的测试桩。

单测只 import 模块（不真跑节点），所以这里的节点 API 只要「能定义类、
能建 Schema」就够：除 ``ComfyNode`` 必须是真类（要当基类用）之外，
其余属性一律返回一个可调用的假对象。
"""

from __future__ import annotations

from typing import Any


class _Dummy:
    """任何调用都返回自己的假对象。"""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        self.args = args
        self.kwargs = kwargs

    def __call__(self, *args: Any, **kwargs: Any) -> "_Dummy":
        return _Dummy(*args, **kwargs)

    def __getattr__(self, name: str) -> "_Dummy":
        return _Dummy()


class ComfyNode:
    """节点基类（单测不需要真节点）。"""


def __getattr__(name: str) -> Any:
    if name.startswith("__"):
        raise AttributeError(name)
    return _Dummy()
