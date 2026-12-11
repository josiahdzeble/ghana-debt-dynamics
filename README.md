# What drove Ghana's public debt up to the 2022 crisis, and back down after it

Ghana's government debt rose from 35% of GDP in 2012 to 93% in 2022, the year the country stopped paying most of its external debt. By 2025 it was back under 50%. This project splits each year's change in the debt ratio into its parts, using the standard debt-dynamics method from IMF and World Bank debt sustainability analysis:

> change in debt = primary deficit + interest + real growth effect + inflation effect + exchange-rate effect + everything else

The code downloads IMF and World Bank data, runs the decomposition, checks the inputs against independent sources, and draws the charts.

![Decomposition by year](outputs/figures/debt_decomposition.png)

## Key findings

**1. The build-up was not a story of interest outrunning growth.** From 2013 to 2019 debt rose 27 percentage points of GDP. Interest added 34 points, but nominal growth wiped out 57 (16 from real growth, 42 from inflation). On its own, the interest-growth mix would have *cut* the debt ratio by 23 points. The effective interest rate on the debt stayed around 9–10% while nominal GDP grew 16–27% a year.

**2. What actually pushed debt up was the cedi, primary deficits and items outside the budget.** Over 2013–2019 the cedi's fall added 21 points (in 2014 alone a dollar came to cost 46% more cedis, and about 40–55% of the debt was in foreign currency). Primary deficits added 12 points. The residual, debt that rose without passing through the budget balance, added 18 points; that is where items like financial-sector bail-outs and energy-sector arrears would appear, though this data cannot say which.

**3. The 2020–2022 surge came from all directions at once.** COVID primary deficits added 20 points, interest 21, and the 2022 depreciation (a dollar cost 42% more cedis on average than in 2021) another 11 points in a single year.

**4. Inflation, not the restructuring, did most of the work bringing debt down.** Debt fell 44 points from 2022 to 2025. Inflation of 26–41% a year in 2022–24 eroded the real value of cedi debt by 52 points. Interest fell from 7.4% of GDP in 2022 to 3.0% in 2023, consistent with the coupon cuts in the domestic debt exchange and the suspension of external payments. The restructuring haircuts sit in the residual, which is only −7 points over the period.

![By phase](outputs/figures/debt_by_phase.png)

## What this means

- For Ghana's debt to stay down, the government needs primary surpluses and a stable cedi. The inflation that helped bring debt down in 2023–24 also cut real incomes, and the IMF projects inflation back at 8%, so it will not help much again.
- About half of Ghana's debt is in foreign currency, so the cedi matters as much as the budget. The commodity-exposure project in this portfolio shows how much the cedi's support comes from gold export earnings.

![Interest vs growth](outputs/figures/interest_vs_growth.png)

## Checks

| Check | Result | Status |
|---|---|---|
| Components add up to the change in debt | exact (gap below 1e-15) | PASS |
| Interest from WEO balances vs the IMF Public Finances database | within 0.02 pp, 2012–2024 | PASS |
| Interest vs World Bank central government interest payments | median gap 0.00 pp, max 0.31 pp | PASS |
| IMF GDP (dollar GDP × exchange rate) vs World Bank GDP in cedi | within 0.5% from 2013 | PASS |
| Foreign-currency share of debt in a plausible range | 39% to 55% | PASS |
| Two IMF debt series agree | **FLAG:** identical to 2018, then the October 2026 WEO is up to 7.7 pp higher (2019–2023) | FLAG |

**The flag matters.** The newer IMF series puts Ghana's 2021 debt at 86.9% of GDP; the IMF's own Public Finances database puts it at 79.2%. The two match exactly before 2019, so this looks like a later revision, probably wider coverage of what counts as government debt. The IMF programme documents should say which. This project uses the newer series; on the older one the 2019–2022 increase would be smaller.

The World Bank's cedi GDP series has a rebasing break between 2012 and 2013 (35% apart from the IMF's in 2012), so the project builds GDP from the IMF's dollar GDP and the average exchange rate instead, which matches the World Bank within 0.5% from 2013 on.

## Method

With d the debt ratio, g nominal GDP growth, r real growth, π the GDP deflator (1+g = (1+r)(1+π)), α the foreign-currency share of debt and e the cedi's depreciation against the dollar:

| Component | Formula |
|---|---|
| Primary deficit | −primary balance (% of GDP) |
| Interest | primary balance − overall balance |
| Real growth | −r / (1+g) × d₍t−1₎ |
| Inflation | −π(1+r) / (1+g) × d₍t−1₎ |
| Exchange rate | α₍t−1₎ × e / (1+g) × d₍t−1₎ |
| Residual | actual change − sum of the above |

Limits to keep in mind:
- **Average, not end-year, exchange rates.** Only annual averages are available here, so valuation effects are approximate. The 2025 cedi recovery was much sharper at year-end than on average, which is partly why 2025 has a large negative residual.
- **Foreign-currency share.** α uses World Bank public and publicly guaranteed external debt as a stand-in for foreign-currency debt. Some domestic debt is dollar-linked and some external debt is in other currencies.
- **2025 figures** are the IMF's October 2026 numbers and may still be revised.

## Run it

```
pip install -r requirements.txt
python src/pipeline.py            # uses cached data in data/
python src/pipeline.py --refresh  # downloads the data again
```

Outputs: `outputs/debt_decomposition.csv` (by year), `outputs/debt_by_phase.csv`, `outputs/checks.csv`, `outputs/check_imf_debt_vintages.csv`, and the charts in `outputs/figures/`.

## Data

- IMF World Economic Outlook and Fiscal Monitor, October 2026 (DataMapper API): gross debt, overall and primary balance, real growth, dollar GDP
- IMF Public Finances in Modern History database (cross-check): debt, interest
- World Bank WDI and International Debt Statistics: exchange rate, public and publicly guaranteed external debt, GDP in cedi, interest payments

## Next steps

- Compare the decomposition with the debt sustainability tables in the IMF's Ghana programme reviews.
- Use end-year exchange rates and the actual currency mix of debt from the Ministry of Finance's debt reports.
- Split the residual using the Ministry's debt bulletins (bail-outs, arrears, restructuring).

---
Author: Josiah Dzeble. Built with Python (pandas, matplotlib), with help from an AI coding assistant; all results were checked against the IMF and World Bank sources.
