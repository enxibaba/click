"""
窗口尺寸确定性生成测试
"""
from utils.fingerprint import stable_window_size

WIDTH_RANGE = (1200, 1400)
ASPECT_RATIOS = [16 / 9, 16 / 10, 4 / 3]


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
