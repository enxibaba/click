"""
指纹稳定性相关工具

为浏览器实例提供确定性的指纹参数（如窗口大小），
使同一账号在多次重启间保持指纹一致，更接近真实用户行为。
"""
import random
from typing import Sequence, Tuple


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
