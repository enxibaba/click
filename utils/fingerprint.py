"""
指纹稳定性相关工具

为浏览器实例提供确定性的指纹参数（如窗口大小），
使同一账号在多次重启间保持指纹一致，更接近真实用户行为。
"""
import random
from typing import List, Optional, Sequence, Tuple


def stable_window_size(
    driver_name: str,
    width_range: Tuple[int, int],
    aspect_ratios: Sequence[float],
) -> Tuple[int, int]:
    """根据浏览器实例名称生成确定性的窗口尺寸

    真实用户的浏览器窗口尺寸长期不变，同一账号不应在每次重启时
    更换窗口尺寸（对网站风控是明显的异常信号），因此使用确定性
    随机源，保证相同 driver_name 每次生成相同尺寸。

    Args:
        driver_name: 浏览器实例名称（账号_渠道类型）
        width_range: 宽度范围（含边界）(最小, 最大)
        aspect_ratios: 可选的宽高比列表

    Returns:
        Tuple[int, int]: (宽度, 高度)
    """
    rng = random.Random(driver_name)
    base_width = rng.randint(*width_range)
    selected_ratio = rng.choice(aspect_ratios)
    height = int(base_width / selected_ratio)
    return base_width, height


def compute_slider_step_durations(
    num_steps: int,
    total_duration: float,
    rng: Optional[random.Random] = None,
) -> List[float]:
    """生成模拟人类拖动习惯的非均匀滑块步长耗时列表

    真实用户拖动滑块通常在前中段较快、临近终点时明显减速微调，并带有微小
    速度抖动；完全等间隔的耗时易被风控识别为脚本行为。

    Args:
        num_steps: 轨迹差值步数
        total_duration: 目标总耗时（秒）
        rng: 可选随机数生成器（便于测试注入）

    Returns:
        List[float]: 与步数等长的每步耗时列表，各项均大于 0 且总和等于 total_duration
    """
    if num_steps <= 0:
        return []

    r = rng if rng is not None else random
    weights: List[float] = []
    denom = max(num_steps - 1, 1)
    for i in range(num_steps):
        p = i / denom
        # 前段权重大致在 0.6 左右，后段按幂次平滑增大以模拟末端减速
        base_weight = 0.6 + 1.8 * (p ** 2.2)
        weights.append(base_weight * r.uniform(0.75, 1.25))

    total_weight = sum(weights)
    return [total_duration * (w / total_weight) for w in weights]
