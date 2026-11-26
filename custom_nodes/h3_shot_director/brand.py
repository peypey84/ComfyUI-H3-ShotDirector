"""ShotDirector / H3镜导台 —— 品牌与目录常量的**唯一来源**。

以前品牌串散在 7 个模块里各写一份，改一次名要动 7 个地方，
漏一个就出现「报告里还是旧名、节点菜单里是新名」。

现在统一在这里定义：

* :data:`PRODUCT_NAME` —— 英文名 ``ShotDirector``（显示层用）；
* :data:`PRODUCT_NAME_CN` —— 中文名 ``H3镜导台``；
* :data:`BRAND` —— 报告/署名沿用的中文品牌名（等于 ``PRODUCT_NAME_CN``）；
* :data:`NODE_PREFIX` —— 节点显示名的英文前缀；
* :data:`OUTPUT_ROOT` / :data:`IMPORT_SUBDIR` / :data:`USER_DIRNAME`
  —— 本项目在 output / input / user 里的专属目录名。

> **项目内简写仍然是 H3SD**：扩展目录 ``h3_shot_director``、节点 id 前缀
> ``H3SD_``、HTTP 路由 ``/h3sd/*``、前端脚本与 CSS 类 ``h3sd-*`` 一律不动
> （改了会打断已交付的工作流与用户画布）。
> 公开节点的 node_id 是 ``H3-ShotDirector``；这里的 ``H3ShotDirector`` 只用于
> **磁盘上的专属目录名**。

> **品牌名可以覆盖，目录名不可以**：
> 显示层品牌名可用环境变量 ``H3SD_PRODUCT_NAME`` / ``H3SD_PRODUCT_NAME_CN``
> 覆盖（不设时就是默认值）；而 output / input / user 里的专属目录名
> **写死不覆盖**——改了会让已有用户的成片、素材与索引"找不到"。
"""

from __future__ import annotations

import os


def _env_override(variable: str, default: str) -> str:
    """读取环境变量作为覆盖值；没设、只有空白时用默认值。

    只有**显示层**的品牌名走这条路。磁盘目录名不经过这里。
    """
    value = os.environ.get(variable, "")
    value = value.strip()
    return value or default


#: 英文名（显示层：节点显示名、界面标题、工作流标题）。
#: 可用环境变量 ``H3SD_PRODUCT_NAME`` 覆盖；不设时保持默认值 ``ShotDirector``。
PRODUCT_NAME = _env_override("H3SD_PRODUCT_NAME", "ShotDirector")
#: 中文名（显示层）。可用环境变量 ``H3SD_PRODUCT_NAME_CN`` 覆盖。
PRODUCT_NAME_CN = _env_override("H3SD_PRODUCT_NAME_CN", "H3镜导台")
#: 品牌署名：报告、节点输出文本里用中文名。
BRAND = PRODUCT_NAME_CN
#: 节点显示名的英文前缀，例如 ``ShotDirector_H3ProductionProfile|生产档位``。
#: 跟着 :data:`PRODUCT_NAME` 走：覆盖英文名时前缀自动跟着变。
NODE_PREFIX = f"{PRODUCT_NAME}_"
#: ComfyUI 节点分类的根目录名。跟着 :data:`PRODUCT_NAME` 走。
CATEGORY_ROOT = PRODUCT_NAME

#: 本项目在 ComfyUI 输出目录下的专属目录。
#: **不提供环境变量覆盖**：目录名一变，已有用户的成片就"消失"了。
OUTPUT_ROOT = "H3ShotDirector"
#: 本项目在 ComfyUI 输入目录下的专属目录（导入/上传的素材）。同上，不覆盖。
IMPORT_SUBDIR = "H3ShotDirector"
#: 本项目在 ComfyUI 用户目录下的专属目录（索引、账本、项目快照）。同上，不覆盖。
USER_DIRNAME = "H3ShotDirector"
#: 公开工作台节点的 node_id（画布上右键搜它就能找到入口）。
#: 旧工作流里的 ``H3ShotDesk`` 由 ``control_desk_nodes`` 里的别名节点兜底。
PUBLIC_NODE_ID = "H3-ShotDirector"

#: **发行版本号** —— 交付目录这一层用的版本（当前 0.91）。
#:
#: 与 :data:`control_desk_state.PRODUCT_VERSION`（产品版本 5.0）是**两条线**：
#: 产品版本管的是「状态格式第几代」（写进项目状态与导演包，改它会让旧状态失配），
#: 发行版本管的是「这一包代码是哪一版」（只读、纯标记，改它不影响任何数据）。
#: 改名或换版本号时只动这一处。
RELEASE_VERSION = "0.91"


__all__ = [
    "BRAND",
    "CATEGORY_ROOT",
    "IMPORT_SUBDIR",
    "NODE_PREFIX",
    "OUTPUT_ROOT",
    "PRODUCT_NAME",
    "PRODUCT_NAME_CN",
    "PUBLIC_NODE_ID",
    "RELEASE_VERSION",
    "USER_DIRNAME",
]
