# Elapsed time per complete gather and score graph

Times are microseconds, averaged over two processes per setting. Each percentage compares a process to the unset control in the same sweep. Negative means faster. The 128-query row uses the ordinary scorer throughout. The last column compares the second unset run to the first.

| Keys | Queries | Unset | 2 spans | 4 spans | 2 forward | 2 reverse | 4 forward | 4 reverse | Control drift |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 32,768 | 256 | 2,002.02 | 1,792.89 | 1,752.70 | -10.61% | -10.29% | -11.79% | -13.11% | +1.55% |
| 131,072 | 256 | 11,704.03 | 7,739.93 | 7,038.81 | -32.59% | -35.10% | -38.99% | -40.70% | +3.50% |
| 262,144 | 256 | 23,131.14 | 15,936.53 | 14,133.87 | -28.61% | -33.51% | -38.15% | -39.61% | +3.69% |
| 131,072 | 128 | 6,133.01 | 6,100.65 | 6,222.63 | +2.18% | -3.15% | +0.59% | +2.30% | +3.53% |
