# Elapsed time per complete gather and score graph

Times are microseconds, averaged over two processes per setting. Each percentage compares a process to the unset control in the same sweep. Negative means faster. The 128-query row uses the ordinary scorer throughout. The last column compares the second unset run to the first.

| Keys | Queries | Unset | 2 spans | 4 spans | 2 forward | 2 reverse | 4 forward | 4 reverse | Control drift |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 32,768 | 256 | 1,914.87 | 1,749.19 | 1,698.88 | -8.62% | -8.69% | -12.19% | -10.38% | +0.70% |
| 131,072 | 256 | 11,666.73 | 7,684.53 | 6,904.41 | -33.80% | -34.46% | -40.42% | -41.21% | +1.67% |
| 262,144 | 256 | 23,288.13 | 15,338.78 | 13,701.80 | -33.18% | -35.06% | -39.92% | -42.37% | +3.32% |
| 131,072 | 128 | 6,158.93 | 6,159.03 | 6,140.59 | +0.98% | -0.96% | +0.24% | -0.83% | +1.09% |
