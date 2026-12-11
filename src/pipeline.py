"""What drove Ghana's public debt up to the 2022 crisis, and back down after it?

Splits the yearly change in Ghana's general government debt-to-GDP ratio into
the standard debt-dynamics components used in IMF and World Bank debt
sustainability analysis:

    change in debt = primary deficit + interest + real growth effect
                     + inflation effect + exchange-rate effect + residual

Data (downloaded and cached in data/ on first run; use --refresh to redownload):
  IMF World Economic Outlook / Fiscal Monitor (Oct 2026), via the IMF DataMapper API
  IMF Public Finances in Modern History database, for a cross-check
  World Bank World Development Indicators / International Debt Statistics

Run:  python src/pipeline.py [--refresh]
"""
import json
import sys
import urllib.request
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
OUT_DIR = ROOT / "outputs"
FIG_DIR = OUT_DIR / "figures"

COUNTRY = "GHA"
START, END = 2012, 2025          # END = last year with actual (not projected) data

IMF_SERIES = {
    "debt": "GGXWDG_NGDP",              # gross debt, % GDP (WEO)
    "overall_balance": "GGXCNL_G01_GDP_PT",   # net lending/borrowing, % GDP (Fiscal Monitor)
    "primary_balance": "GGXONLB_G01_GDP_PT",  # primary net lending/borrowing, % GDP (Fiscal Monitor)
    "real_growth": "NGDP_RPCH",         # real GDP growth, %
    "gdp_usd_bn": "NGDPD",              # nominal GDP, USD bn
}
IMF_CROSSCHECK = {"debt_pfmh": "d", "interest_pfmh": "ie"}   # Public Finances in Modern History
WB_SERIES = {
    "fx_avg": "PA.NUS.FCRF",            # cedi per USD, period average
    "ppg_external_usd": "DT.DOD.DPPG.CD",     # public & publicly guaranteed external debt, USD
    "gdp_lcu": "NY.GDP.MKTP.CN",        # nominal GDP, cedi
    "interest_lcu_wb": "GC.XPN.INTP.CN",      # central government interest payments, cedi
}


def fetch(url, path, refresh):
    if refresh or not path.exists():
        with urllib.request.urlopen(url, timeout=60) as r:
            path.write_bytes(r.read())
    return json.loads(path.read_text())


def load(refresh=False):
    DATA_DIR.mkdir(exist_ok=True)
    cols = {}
    for name, code in {**IMF_SERIES, **IMF_CROSSCHECK}.items():
        d = fetch(f"https://www.imf.org/external/datamapper/api/v1/{code}/{COUNTRY}",
                  DATA_DIR / f"imf_{code}.json", refresh)
        vals = d.get("values", {}).get(code, {}).get(COUNTRY, {})
        cols[name] = pd.Series({int(y): float(v) for y, v in vals.items()})
    for name, code in WB_SERIES.items():
        d = fetch(f"https://api.worldbank.org/v2/country/{COUNTRY}/indicator/{code}?format=json&per_page=100",
                  DATA_DIR / f"wb_{code}.json", refresh)
        cols[name] = pd.Series({int(x["date"]): x["value"] for x in d[1] if x["value"] is not None})
    return pd.DataFrame(cols).sort_index()


def decompose(df):
    """Debt-dynamics decomposition, all in percentage points of GDP.

    With d = debt/GDP, g = nominal growth, gr = real growth, pi = GDP deflator
    growth (1+g = (1+gr)(1+pi)), alpha = foreign-currency share of debt and
    e = cedi depreciation against the dollar:
        growth effect    = -gr/(1+g) * d[t-1]
        inflation effect = -pi(1+gr)/(1+g) * d[t-1]
        FX effect        = alpha[t-1] * e/(1+g) * d[t-1]
        interest         = primary balance - overall balance
        primary deficit  = -primary balance
        residual         = whatever is left (debt relief, restructuring haircuts,
                           arrears, bank bail-outs, timing of FX valuation, ...)
    """
    out = pd.DataFrame(index=df.index)
    # Nominal GDP in cedi consistent with the IMF debt ratio: WEO dollar GDP times
    # the average exchange rate (how the WEO converts it). The World Bank cedi series
    # has a rebasing break in 2013, so it is used only as a check.
    df = df.assign(gdp_lcu=df["gdp_usd_bn"] * 1e9 * df["fx_avg"])
    d_prev = df["debt"].shift(1)
    g = df["gdp_lcu"] / df["gdp_lcu"].shift(1) - 1
    gr = df["real_growth"] / 100
    pi = (1 + g) / (1 + gr) - 1
    e = df["fx_avg"] / df["fx_avg"].shift(1) - 1
    debt_lcu = df["debt"] / 100 * df["gdp_lcu"]
    alpha = (df["ppg_external_usd"] * df["fx_avg"]) / debt_lcu

    out["debt"] = df["debt"]
    out["change"] = df["debt"].diff()
    out["primary_deficit"] = -df["primary_balance"]
    out["interest"] = df["primary_balance"] - df["overall_balance"]
    out["real_growth"] = -gr / (1 + g) * d_prev
    out["inflation"] = -pi * (1 + gr) / (1 + g) * d_prev
    out["exchange_rate"] = alpha.shift(1) * e / (1 + g) * d_prev
    parts = ["primary_deficit", "interest", "real_growth", "inflation", "exchange_rate"]
    out["explained"] = out[parts].sum(axis=1)
    out["residual"] = out["change"] - out["explained"]
    out["nominal_growth_pct"] = g * 100
    out["deflator_pct"] = pi * 100
    out["depreciation_pct"] = e * 100
    out["fx_share_of_debt_pct"] = alpha * 100
    return out.loc[START:END]


def checks(df, dec):
    rows = []
    # 1. The identity: components + residual must add back to the change
    gap = (dec[["primary_deficit", "interest", "real_growth", "inflation",
                "exchange_rate", "residual"]].sum(axis=1) - dec["change"]).abs().max()
    rows.append(("Components add up to the change in debt", f"max gap {gap:.1e} pp", gap < 1e-9))
    # 2. Interest from WEO balances vs the Public Finances database
    x = df.loc[START:END, ["interest_pfmh"]].join(dec["interest"]).dropna()
    diff = (x["interest"] - x["interest_pfmh"]).abs().max()
    rows.append(("Interest (WEO balances) vs Public Finances database",
                 f"max difference {diff:.2f} pp over {x.index.min()}-{x.index.max()}", diff < 0.5))
    # 3. Interest vs World Bank central government interest / GDP
    gdp_imf = df["gdp_usd_bn"] * 1e9 * df["fx_avg"]
    wb = (df["interest_lcu_wb"] / gdp_imf * 100).loc[START:END]
    y = pd.concat([dec["interest"], wb.rename("wb")], axis=1).dropna()
    diff3 = (y["interest"] - y["wb"]).abs()
    rows.append(("Interest vs World Bank central government interest",
                 f"median difference {diff3.median():.2f} pp, max {diff3.max():.2f} pp ({diff3.idxmax()})",
                 diff3.median() < 1.0))
    # 4. GDP: IMF USD GDP x exchange rate vs World Bank cedi GDP
    imf_lcu = df["gdp_usd_bn"] * 1e9 * df["fx_avg"]
    rel = ((imf_lcu / df["gdp_lcu"] - 1) * 100).loc[START:END].abs()
    after = rel.loc[2013:]
    rows.append(("IMF GDP (USD x rate) vs World Bank GDP in cedi",
                 f"within {after.max():.1f}% from 2013; {rel.loc[START]:.0f}% apart in {START} "
                 "(World Bank series not rebased before 2013, so IMF GDP is used)", after.max() < 3))
    # 5. Two IMF debt series
    z = df.loc[START:END, ["debt", "debt_pfmh"]].dropna()
    dd = (z["debt"] - z["debt_pfmh"])
    rows.append(("WEO Oct 2026 debt vs Public Finances database debt",
                 f"WEO higher by up to {dd.max():.1f} pp ({dd.idxmax()}); identical to 2018",
                 dd.abs().max() < 2))
    # 6. Foreign-currency share is plausible
    a = dec["fx_share_of_debt_pct"]
    rows.append(("Foreign-currency share of debt in a plausible range",
                 f"{a.min():.0f}% to {a.max():.0f}%", a.between(20, 90).all()))
    out = pd.DataFrame(rows, columns=["check", "result", "pass"])
    out["status"] = out.pop("pass").map({True: "PASS", False: "FLAG"})
    return out, z.assign(gap=dd)


def periods(dec):
    cols = ["change", "primary_deficit", "interest", "real_growth", "inflation", "exchange_rate", "residual"]
    spans = {"Build-up 2013-2019": (2013, 2019), "Shock and crisis 2020-2022": (2020, 2022),
             "Default and restructuring 2023-2025": (2023, 2025)}
    return pd.DataFrame({k: dec.loc[a:b, cols].sum() for k, (a, b) in spans.items()}).T.round(1)


LABELS = {"primary_deficit": "Primary deficit", "interest": "Interest",
          "real_growth": "Real growth", "inflation": "Inflation",
          "exchange_rate": "Cedi depreciation", "residual": "Other (residual)"}
COLORS = {"primary_deficit": "#c0504d", "interest": "#e08a3c", "real_growth": "#4f81bd",
          "inflation": "#8db3e2", "exchange_rate": "#7f3f98", "residual": "#a6a6a6"}


def chart_waterfall(dec):
    parts = list(LABELS)
    fig, ax = plt.subplots(figsize=(11, 5.5))
    years = dec.index.values
    pos = pd.Series(0.0, index=dec.index)
    neg = pd.Series(0.0, index=dec.index)
    for p in parts:
        v = dec[p]
        bottom = v.where(v < 0, pos).where(v >= 0, neg)
        ax.bar(years, v, bottom=bottom, color=COLORS[p], label=LABELS[p], width=0.7)
        pos += v.clip(lower=0)
        neg += v.clip(upper=0)
    ax.plot(years, dec["change"], "k_", markersize=22, mew=3, label="Actual change in debt")
    ax.axhline(0, color="black", lw=0.8)
    ax.set_title("Ghana: what changed the public debt ratio each year (percentage points of GDP)")
    ax.set_ylabel("pp of GDP")
    ax.set_xticks(years)
    ax.legend(ncol=4, fontsize=8, loc="lower left", frameon=False)
    ax.text(0.99, 0.01, "Source: IMF WEO/Fiscal Monitor Oct 2026, World Bank WDI/IDS; author's decomposition",
            transform=ax.transAxes, ha="right", va="bottom", fontsize=7, color="grey")
    fig.tight_layout()
    fig.savefig(FIG_DIR / "debt_decomposition.png", dpi=150)
    plt.close(fig)


def chart_periods(per):
    parts = list(LABELS)
    fig, ax = plt.subplots(figsize=(9, 5))
    x = range(len(per))
    pos = pd.Series(0.0, index=per.index)
    neg = pd.Series(0.0, index=per.index)
    for p in parts:
        v = per[p]
        bottom = v.where(v < 0, pos).where(v >= 0, neg)
        ax.bar(x, v, bottom=bottom, color=COLORS[p], label=LABELS[p], width=0.6)
        pos += v.clip(lower=0)
        neg += v.clip(upper=0)
    for i, (k, c) in enumerate(per["change"].items()):
        ax.plot(i, c, "k_", markersize=40, mew=3)
        ax.annotate(f"net {c:+.1f} pp", (i, c), xytext=(28, 0), textcoords="offset points",
                    va="center", fontsize=9, fontweight="bold")
    ax.axhline(0, color="black", lw=0.8)
    ax.set_xticks(list(x))
    ax.set_xticklabels(per.index, fontsize=9)
    ax.set_ylabel("pp of GDP, summed over the period")
    ax.set_title("Ghana's debt ratio by phase: what pushed it up and what pulled it down")
    ax.legend(ncol=3, fontsize=8, loc="lower left", frameon=False)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "debt_by_phase.png", dpi=150)
    plt.close(fig)


def chart_interest_growth(dec):
    fig, ax = plt.subplots(figsize=(9, 4.5))
    eff = dec["interest"] / dec["debt"].shift(1) * 100
    ax.plot(dec.index, eff, marker="o", label="Effective interest rate on debt (%)", color="#e08a3c")
    ax.plot(dec.index, dec["nominal_growth_pct"], marker="o", label="Nominal GDP growth (%)", color="#4f81bd")
    ax.set_title("Ghana: interest bill vs. nominal growth")
    ax.legend(frameon=False)
    ax.set_ylabel("%")
    ax.text(0.99, 0.01, "Effective rate = interest paid / previous year's debt",
            transform=ax.transAxes, ha="right", va="bottom", fontsize=7, color="grey")
    fig.tight_layout()
    fig.savefig(FIG_DIR / "interest_vs_growth.png", dpi=150)
    plt.close(fig)


def main():
    refresh = "--refresh" in sys.argv
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    df = load(refresh)
    dec = decompose(df)
    chk, debt_gap = checks(df, dec)
    per = periods(dec)
    dec.round(2).to_csv(OUT_DIR / "debt_decomposition.csv", index_label="year")
    per.to_csv(OUT_DIR / "debt_by_phase.csv", index_label="phase")
    chk.to_csv(OUT_DIR / "checks.csv", index=False)
    debt_gap.round(2).to_csv(OUT_DIR / "check_imf_debt_vintages.csv", index_label="year")
    chart_waterfall(dec)
    chart_periods(per)
    chart_interest_growth(dec)
    print(chk.to_string(index=False))
    print()
    print(per.to_string())
    print()
    print(dec.round(1).to_string())
    print(f"\nOutputs written to {OUT_DIR}")


if __name__ == "__main__":
    main()
