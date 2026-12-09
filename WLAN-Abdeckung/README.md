# Numerical simulation and optimization of Wi-Fi coverage

The Jupyter notebook simulates received signal power on a single floor at 2.4 and 5 GHz, compares three propagation models, and finds how many access points to install and where to place them. It includes coverage heatmaps, coverage by zone, a comparison of exhaustive and greedy search, a sensitivity analysis, validation against 2.4 GHz field measurements, and an MPI benchmark.

## Start in JupyterLab

From the repository root, start the existing Docker environment with an additional mount for the project.

```powershell
docker compose -f Jupiter-Lab/compose.yaml -f WLAN-Abdeckung/compose.wlan.yaml up --build
```

Open `WLAN-Abdeckung/WLAN-Abdeckung.ipynb` in JupyterLab and run all cells. [Open JupyterLab](http://127.0.0.1:8888/lab)

For a local setup with Python 3.12 or later, run the following in PowerShell.

```powershell
Set-Location WLAN-Abdeckung
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m jupyterlab
```

On Linux and macOS, the virtual environment's Python interpreter is at `.venv/bin/python`. The sequential sections run with the dependencies in `requirements.txt`. The measurement and MPI sections display the saved results when you open the notebook. When rerun, they read the locally generated CSV files from `ergebnisse/`.

## Custom floor plans and scenarios

`data/buero.json` describes a fictional office floor. Set the floor plan, grid spacing, coverage threshold, AP budget, and objective weights in the first notebook code cell. The notebook evaluates each frequency band separately.

| JSON field | Description |
| --- | --- |
| `zones` | Simple polygons with disjoint interiors. List vertices in meters and omit the repeated closing vertex. `weight` sets the priority per unit area. |
| `walls` | Segments with `start`, `end`, `material`, and `thickness_m`. Model windows and closed doors as separate adjoining segments, and open doors as gaps. |
| `materials` | Attenuation in dB at normal incidence for `reference_thickness_m`. Use `2.4` and `5` as the frequency keys. |
| `candidates` | Unique AP names and locations. Optional `tx_dbm` and `gain_dbi` default to 17 dBm and 2 dBi, respectively. |
| `existing` | Candidate AP names in the existing configuration. |
| `grid_step_m`, `rx_gain_dbi` | Maximum grid spacing in meters and receive antenna gain in dBi. |

Grid cells have equal area. The grid includes a cell if its center lies within the building. When a center falls exactly on a shared boundary, the first listed zone takes precedence. The Multi-Wall model follows the direct path. It scales attenuation linearly with thickness and applies `1 / max(cos(θ), 0.25)`, where θ is the angle from the wall normal. An exact intersection at the shared endpoint of collinear segments counts toward the segment with the later start point in coordinate order. Paths along a wall and intersections at the transmitter or receiver contribute zero crossings. Material values are modeling assumptions. The simulation reports RSSI from the strongest AP at each location. Multipath propagation, SINR, channel interference, and throughput are outside the model's scope.

## Evaluate field measurements

Run the command from the project directory. Use `python` inside the container or the `.venv` interpreter shown above in PowerShell.

```text
python -m wlan.campusrssi
```

The importer downloads `nodeloc_ss.csv` from a fixed CampusRSSI commit. To use a local copy, pass `--source path/to/nodeloc_ss.csv`. The importer takes the median observed RSSI per AP and receiver location and excludes locations outside the digitized floor plan. The test split holds out entire 2.4 m × 2.4 m blocks. The notebook compares model errors before and after calibration on the same test data.

The wall segments in `data/campusrssi.json` are approximate digitizations of the High-Obs figure. Wall thickness, material attenuation, and transmit power are assumed values. The model omits the movable obstacles shown in the figure. The measurement campaign used 2.4 GHz. Yoon et al. and You et al. provide the data and the AP coordinates. [CampusRSSI repository](https://github.com/jinyi-yoon/CampusRSSI/tree/ebec1ee0c5662d95f37d073101cedbd82b57f568) · [Dataset paper](https://doi.org/10.1109/PerComWorkshops65533.2025.00167)

To use your own measurements, set `VALIDATION_PLAN` and `MEASUREMENT_FILE` in the notebook. Use the CSV header `x_m,y_m,ap,band_ghz,rssi_dbm,split` and set `band_ghz` to `2.4` or `5`. The `ap` field refers to an AP name in the floor plan. Assign every sample at a given location to the same split, either `calibration` or `test`, and omit undetected signals. Record RSSI by BSSID at known locations and document transmit power. Taking the median of several measurements at each location reduces short-term fluctuations.

## Reproduce the MPI benchmark

Run the benchmark from the project directory or from `/workspace/WLAN-Abdeckung` in the Jupyter container. With Open MPI, add `--oversubscribe` if the container provides fewer slots than requested processes.

```sh
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
python -m wlan.benchmark --repeats 7 --output ergebnisse/benchmark-seq.csv
for p in 1 2 4; do
  mpiexec -n "$p" python -m mpi4py -m wlan.benchmark --mpi --repeats 7 --output "ergebnisse/benchmark-mpi-$p.csv"
done
```

On Windows AMD64, run the following from the project directory using Intel MPI. [mpi4py installation guide](https://mpi4py.github.io/mpi4py/stable/html/install.html)

```powershell
.\.venv\Scripts\python.exe -m pip install mpi4py impi-rt
$env:I_MPI_ROOT = (Resolve-Path .venv/Library).Path
$env:OMP_NUM_THREADS = '1'
$env:OPENBLAS_NUM_THREADS = '1'
.\.venv\Scripts\python.exe -m wlan.benchmark --repeats 7 --output ergebnisse/benchmark-seq.csv
foreach ($p in 1, 2, 4) {
    .\.venv\Library\bin\mpiexec.exe -n $p .\.venv\Scripts\python.exe -m mpi4py -m wlan.benchmark --mpi --repeats 7 --output "ergebnisse/benchmark-mpi-$p.csv"
}
```

By default, the benchmark runs the Multi-Wall simulation at 5 GHz and uses the same exhaustive search at every process count. It measures each phase, including communication, and the total runtime. Timing starts after grid creation, process startup, and warm-up, and ends before writing the CSV. The last notebook section checks that the AP selection and objective score agree across process counts and computes speedup and parallel efficiency for each problem size.

## References

- [ITU-R P.525-5 on free-space attenuation](https://www.itu.int/rec/R-REC-P.525-5-202411-I/en)
- [ITU-R P.1238-13 on indoor propagation models](https://www.itu.int/rec/R-REC-P.1238-13-202509-I/en)
- [mpi4py tutorial on collective communication](https://mpi4py.github.io/mpi4py/stable/html/tutorial.html)
