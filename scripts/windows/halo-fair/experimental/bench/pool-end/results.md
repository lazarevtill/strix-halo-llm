# Paired input-fill results

Positive percentages mean less elapsed CPU time with the copy removed. Each row covers 11 shapes and 88 pairs. AB times the original first. BA times it second. Times are medians across pairs. The reduction is the median of individual paired ratios.

| Limit | Queries | Positions per sequence | A µs | B µs | Reduction | AB | BA | Slower pairs |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 16 | 1 per sequence | 8,192 | 17.343 | 12.800 | +25.73% | +25.85% | +25.67% | 0 |
| 16 | 1 per sequence | 135,094 | 273.675 | 208.950 | +24.24% | +23.87% | +24.73% | 2 |
| 16 | 1 per sequence | 1,048,576 | 2816.450 | 1723.350 | +37.55% | +35.52% | +39.80% | 1 |
| 16 | 256 total | 8,192 | 495.525 | 500.100 | -0.20% | +1.33% | -1.13% | 46 |
| 16 | 256 total | 135,094 | 1653.850 | 1511.950 | +9.37% | +2.40% | +12.20% | 19 |
| 16 | 256 total | 1,048,576 | 9904.100 | 8933.300 | +9.58% | +8.56% | +11.14% | 2 |
| 80 | 1 per sequence | 8,192 | 15.801 | 11.808 | +25.80% | +25.55% | +26.02% | 0 |
| 80 | 1 per sequence | 135,094 | 235.075 | 176.050 | +24.27% | +23.78% | +24.87% | 0 |
| 80 | 1 per sequence | 1,048,576 | 2773.600 | 1711.900 | +37.07% | +35.94% | +37.85% | 0 |
| 80 | 256 total | 8,192 | 42.550 | 38.100 | +10.11% | +10.68% | +10.01% | 1 |
| 80 | 256 total | 135,094 | 975.800 | 857.000 | +8.73% | +3.05% | +15.68% | 19 |
| 80 | 256 total | 1,048,576 | 8769.450 | 7754.650 | +11.14% | +10.22% | +12.17% | 0 |

## Across all three lengths

Each row pools 264 pairs with equal weight per shape. A single case can differ substantially.

| Limit | Queries | Reduction | AB | BA | Slower pairs |
| ---: | --- | ---: | ---: | ---: | ---: |
| 16 | 1 per sequence | +25.88% | +25.78% | +26.01% | 3 |
| 16 | 256 total | +6.79% | +4.79% | +8.67% | 67 |
| 80 | 1 per sequence | +25.98% | +25.64% | +26.26% | 0 |
| 80 | 256 total | +10.57% | +9.21% | +11.51% | 20 |
