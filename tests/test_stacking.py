import pytest

from playbook.portfolio import stack_reason


def test_stack_reason_policies():
    assert stack_reason("all", [False, False]) is None
    assert stack_reason(None, [False]) is None
    assert stack_reason("none", []) is None                                   # chưa có lệnh cùng chiều
    assert stack_reason("none", [True]) == "same_direction_open"
    assert stack_reason("protected", [True, True]) is None                    # mọi lệnh cùng chiều đã hết rủi ro
    assert stack_reason("protected", [True, False]) == "same_direction_at_risk"
    with pytest.raises(ValueError):
        stack_reason("abc", [True])


def test_group_limit_from_params():
    from playbook.portfolio import Limits
    lim = Limits.from_params({"max_positions": 3, "initial_equity": 50, "group_limits": {"reversal": 1}})
    assert lim.group_cap("reversal") == 1 and lim.group_cap(None) is None and lim.group_cap("x") is None


def test_separate_group_has_own_slot():
    import pandas as pd
    from playbook.portfolio import Limits
    lim = Limits(1, separate=("reversal",), group_limits=(("reversal", 1),))
    assert lim.separate == ("reversal",) and lim.group_cap("reversal") == 1
    assert Limits.from_params({"max_positions": 2, "initial_equity": 100, "separate_groups": ["reversal"]}).separate == ("reversal",)
