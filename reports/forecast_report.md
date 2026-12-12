# Rapport de prévisions

Backtest sur les 12 derniers mois, projection sur 6 mois.

| Série | Modèle | MAE | RMSE | MAPE | Retenu |
|---|---|---:|---:|---:|:-:|
| revenue | seasonal_naive | 623,039 | 688,014 | 8.95% |  |
| revenue | holt_winters | 328,242 | 403,392 | 4.75% | ✔ |
| revenue | ridge_trend_season | 366,399 | 458,300 | 5.63% |  |
| expenses | seasonal_naive | 14,229 | 16,265 | 4.62% |  |
| expenses | holt_winters | 12,983 | 14,114 | 4.34% |  |
| expenses | ridge_trend_season | 12,625 | 14,603 | 4.19% | ✔ |
