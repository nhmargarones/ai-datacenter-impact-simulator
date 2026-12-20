# Workload-shifting comparison (Phase 3c)

Four 100 MW sites at 75% utilization, PUE 1.52, 8,757 hours of 2022 data (Berkeley Lab Water IMPACT v1.1). Grid-side carbon and power-plant water only.

## Hourly-average intensities

|             | grid operator   |   avg kg CO2e/kWh |   avg L/kWh |   avg L/kWh (no hydro) |
|:------------|:----------------|------------------:|------------:|-----------------------:|
| Seattle     | SCL             |             0.014 |       3.505 |                  0.128 |
| Phoenix     | SRP             |             0.23  |      12.642 |                  1.633 |
| Chicago     | PJM             |             0.36  |       1.954 |                  1.303 |
| N. Virginia | PJM             |             0.36  |       1.954 |                  1.303 |

## Results

|   flexible_share | strategy               |   co2e_kt |   water_ML |   water_no_hydro_ML |   co2e_kt_vs_base_pct |   water_ML_vs_base_pct |   water_no_hydro_ML_vs_base_pct |
|-----------------:|:-----------------------|----------:|-----------:|--------------------:|----------------------:|-----------------------:|--------------------------------:|
|              0   | no shifting            |     963.7 |    20022.1 |              4358.2 |                   0   |                    0   |                             0   |
|              0.1 | carbon-aware           |     872.9 |    19419.2 |              3973.5 |                  -9.4 |                   -3   |                            -8.8 |
|              0.1 | water-aware            |     991.4 |    18762.6 |              4386   |                   2.9 |                   -6.3 |                             0.6 |
|              0.1 | water-aware (no hydro) |     872.9 |    19419   |              3973.5 |                  -9.4 |                   -3   |                            -8.8 |
|              0.2 | carbon-aware           |     839.6 |    21228.9 |              3988.1 |                 -12.9 |                    6   |                            -8.5 |
|              0.2 | water-aware            |    1032   |    17527.9 |              4450.5 |                   7.1 |                  -12.5 |                             2.1 |
|              0.2 | water-aware (no hydro) |     873.3 |    18604   |              3900.3 |                  -9.4 |                   -7.1 |                           -10.5 |
|              0.3 | carbon-aware           |     813.6 |    23340.2 |              4052.6 |                 -15.6 |                   16.6 |                            -7   |
|              0.3 | water-aware            |    1074.2 |    16296.3 |              4519.7 |                  11.5 |                  -18.6 |                             3.7 |
|              0.3 | water-aware (no hydro) |     885   |    17762.6 |              3866.1 |                  -8.2 |                  -11.3 |                           -11.3 |

## Where the flexible work goes (average IT MW, 20% flexible)

| strategy               |   Seattle_avg_MW |   Phoenix_avg_MW |   Chicago_avg_MW |   N. Virginia_avg_MW |
|:-----------------------|-----------------:|-----------------:|-----------------:|---------------------:|
| carbon-aware           |            100   |             79.6 |             60.4 |                 60   |
| water-aware            |             64.9 |             62.5 |             79.9 |                 92.6 |
| water-aware (no hydro) |            100   |             61.3 |             78.7 |                 60   |

Limitations: Chicago and N. Virginia share the PJM grid-operator data; on-site cooling water held constant; no network latency or job-deadline limits; 2022 grid mix.