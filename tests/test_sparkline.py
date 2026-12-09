from watchterm.ui.sparkline import BLOCKS, cpu_color, mem_growth_color, sparkline


def test_empty_series():
    assert sparkline([]) == ""


def test_constant_series():
    s = sparkline([5.0, 5.0, 5.0], width=10)
    assert len(s) == 3
    assert len(set(s)) == 1


def test_width_clamp():
    assert len(sparkline([1, 2, 3, 4, 5], width=2)) == 2


def test_blocks_ascending_with_values():
    s = sparkline([0.0, 5.0, 10.0], width=10)
    assert s[0] in BLOCKS and s[-1] in BLOCKS
    assert BLOCKS.index(s[0]) < BLOCKS.index(s[-1])


def test_cpu_color_thresholds():
    assert cpu_color(10) == "green"
    assert cpu_color(70) == "yellow"
    assert cpu_color(90) == "bold red"


def test_mem_growth_color_thresholds():
    assert mem_growth_color(1) == "green"
    assert mem_growth_color(15) == "yellow"
    assert mem_growth_color(30) == "bold red"
