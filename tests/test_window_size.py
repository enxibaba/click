"""
窗口尺寸确定性生成与滑块步长耗时测试
"""
import random

from utils.fingerprint import compute_slider_step_durations, stable_window_size

WIDTH_RANGE = (1200, 1400)
ASPECT_RATIOS = [16 / 9, 16 / 10]


class TestStableWindowSize:
    """stable_window_size 函数测试"""

    def test_same_driver_name_stable(self):
        """同一 driver_name 多次生成尺寸一致"""
        first = stable_window_size("张三_1", WIDTH_RANGE, ASPECT_RATIOS)
        second = stable_window_size("张三_1", WIDTH_RANGE, ASPECT_RATIOS)
        assert first == second

    def test_size_within_bounds(self):
        """生成尺寸落在预期范围内"""
        min_height = int(WIDTH_RANGE[0] / max(ASPECT_RATIOS))
        max_height = int(WIDTH_RANGE[1] / min(ASPECT_RATIOS))
        for name in ("李四_5", "王五_3", "account-a_1"):
            width, height = stable_window_size(name, WIDTH_RANGE, ASPECT_RATIOS)
            assert WIDTH_RANGE[0] <= width <= WIDTH_RANGE[1]
            assert min_height <= height <= max_height

    def test_different_driver_names_vary(self):
        """不同账号生成的尺寸存在分布差异"""
        sizes = {
            stable_window_size(f"账号{i}_1", WIDTH_RANGE, ASPECT_RATIOS)
            for i in range(50)
        }
        assert len(sizes) > 1


class TestSliderStepDurations:
    """compute_slider_step_durations 函数测试"""

    def test_empty_or_non_positive_steps(self):
        """步数非正时返回空列表"""
        assert compute_slider_step_durations(0, 3.5) == []
        assert compute_slider_step_durations(-5, 3.5) == []

    def test_sum_positive_and_deceleration(self):
        """步数一致、每步大于 0、总和等于目标时长且后段平均减速"""
        rng = random.Random(42)
        durations = compute_slider_step_durations(100, 3.5, rng=rng)
        assert len(durations) == 100
        assert all(d > 0 for d in durations)
        assert abs(sum(durations) - 3.5) < 1e-9

        # 非均匀性验证：各步耗时不应全部相等
        assert len(set(round(d, 6) for d in durations)) > 1

        # 末端（后 20%）平均单步耗时应明显大于前段（前 20%）
        first_chunk_avg = sum(durations[:20]) / 20
        last_chunk_avg = sum(durations[-20:]) / 20
        assert last_chunk_avg > first_chunk_avg
