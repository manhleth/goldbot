import numpy as np
import pandas as pd

from playbook.wedge_quality import WedgeJudge

T0 = pd.Timestamp("2025-01-06", tz="UTC")
CFG = {"touch_tol_atr": 0.3, "min_touches_each": 2, "min_touches_total": 5, "max_violations": 0,
       "min_alternations": 3, "min_converge": 0.3}


def _frame(closes):
    c = np.asarray(closes, float)
    times = pd.date_range(T0, periods=len(c), freq="1D")
    return pd.DataFrame({"time": times, "close_time": times + pd.Timedelta(days=1), "open": c, "high": c + 0.5,
                         "low": c - 0.5, "close": c})


# nêm giảm hội tụ: đỉnh 110 → 106 → 102, đáy 100 → 98.5 → 97, rồi phá lên ở nến cuối
WEDGE = [105, 107.5, 109.5, 107, 104, 101.5, 99.5, 102, 104.5, 105.5, 103, 100, 98, 99.5, 101, 101.5, 100, 97.8,
         96.5, 98, 100, 104]


def _edges(df, upper, lower):
    t = lambda i: str(df["time"].iat[i])
    return [[t(upper[0]), upper[1], t(upper[2]), upper[3]], [t(lower[0]), lower[1], t(lower[2]), lower[3]]]


def test_clean_wedge_passes_and_two_point_line_fails():
    df = _frame(WEDGE)
    judge = WedgeJudge(df, 1, 3, CFG)
    k = len(df) - 1
    good = judge.check(_edges(df, (2, 110.0, 15, 102.0), (6, 99.0, 18, 96.0)), k)
    assert good.touches[0] >= 2 and good.touches[1] >= 2 and good.converge >= 0.3
    # cạnh trên vẽ quá dốc (nối 110 với 100): các đỉnh sau nằm ngoài cạnh → vi phạm
    bad = judge.check(_edges(df, (2, 110.0, 15, 100.0), (6, 99.0, 18, 96.0)), k)
    assert bad.violations >= 1 and not bad.ok and bad.reason is not None
