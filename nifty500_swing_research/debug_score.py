import traceback
from pathlib import Path

import pandas as pd
import yfinance as yf

code = Path(r"d:\ShaProjects\nifty500_swing_research\screen_10pct_swing.py").read_text()
ns = {"__file__": r"d:\ShaProjects\nifty500_swing_research\screen_10pct_swing.py"}
exec(compile(code.replace('if __name__ == "__main__":\n    main()\n', ""), "screen", "exec"), ns)

d = yf.download("RELIANCE.NS", period="9mo", auto_adjust=True, progress=False)
print("raw columns", d.columns)
if isinstance(d.columns, pd.MultiIndex):
    d.columns = [str(c[0]).lower() for c in d.columns]
else:
    d.columns = [str(c).lower() for c in d.columns]
print(d.head())
print(d.columns.tolist(), len(d))
try:
    row = ns["score_symbol"]("RELIANCE", "Oil", "Reliance", d)
    print(row)
except Exception:
    traceback.print_exc()
