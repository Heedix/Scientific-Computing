# Numerische Simulation und Optimierung der WLAN-Abdeckung

Das Jupyter-Notebook simuliert die Empfangsleistung auf einer Etage bei 2,4 und 5 GHz, vergleicht drei Ausbreitungsmodelle und sucht nach Anzahl und Position geeigneter Access Points. Die Auswertung enthält Heatmaps, Abdeckung je Zone, den Vergleich von vollständiger Suche und Greedy, eine Sensitivitätsanalyse, Feldmessungen bei 2,4 GHz und einen MPI-Benchmark.

## In JupyterLab starten

Vom Repository-Hauptverzeichnis aus lässt sich die vorhandene Docker-Umgebung mit einem zusätzlichen Mount starten.

```powershell
docker compose -f Jupiter-Lab/compose.yaml -f WLAN-Abdeckung/compose.wlan.yaml up --build
```

In [JupyterLab](http://127.0.0.1:8888/lab) `WLAN-Abdeckung/WLAN-Abdeckung.ipynb` öffnen und alle Zellen ausführen. Für einen lokalen Start in PowerShell mit Python 3.12 oder neuer:

```powershell
Set-Location WLAN-Abdeckung
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m jupyterlab
```

Unter Linux und macOS liegt der Python-Interpreter unter `.venv/bin/python`. Der sequenzielle Notebook-Teil braucht keine MPI-Laufzeit. Die Mess- und MPI-Abschnitte lesen lokal erzeugte CSV-Dateien aus `ergebnisse/` und zeigen die gespeicherten Ausgaben bis zum nächsten Ausführen.

## Eigene Grundrisse und Szenarien

`data/buero.json` enthält eine frei entworfene Beispieletage. Die erste Notebook-Zelle legt Grundriss, Rasterweite, Versorgungsschwelle, AP-Budget und Gewichte der Zielfunktion fest. Beide Frequenzbänder werden unabhängig bewertet.

| JSON-Feld | Bedeutung |
| --- | --- |
| `zones` | Einfache, nicht überlappende Polygone ohne doppelten Schließpunkt. `weight` ist die Priorität je Flächeneinheit. Koordinaten in Metern. |
| `walls` | Segmente mit `start`, `end`, `material` und `thickness_m`. Fenster und geschlossene Türen sind separate, angrenzende Segmente. Eine offene Tür ist eine Lücke. |
| `materials` | Dämpfung in dB bei senkrechtem Durchtritt, bezogen auf `reference_thickness_m`. Schlüssel der Frequenzwerte sind `2.4` und `5`. |
| `candidates` | Eindeutige AP-Namen und Positionen. `tx_dbm` und `gain_dbi` sind optional und betragen standardmäßig 17 dBm bzw. 2 dBi. |
| `existing` | Liste der Kandidatennamen der Bestandskonfiguration. |
| `grid_step_m`, `rx_gain_dbi` | Maximale Rasterweite in Metern und Empfangsantennengewinn in dBi. |

Die Rasterzellen sind gleich groß. Ihre Mittelpunkte bestimmen, welche Zellen innerhalb des Gebäudes liegen. Auf einer gemeinsamen Zonengrenze gilt bei Gleichstand die erste aufgeführte Zone. Das Multi-Wall-Modell nutzt den direkten Pfad. Es skaliert die Dämpfung linear mit der Dicke und mit `1 / max(cos(θ), 0.25)` für den Einfallswinkel θ zur Wandnormalen. Ein exakter Schnitt an einem geteilten Endpunkt kollinearer Segmente fällt in das Segment mit dem größeren Startpunkt. Kollineare Pfade und Schnitte am Sender oder Empfänger zählen als null Durchtritte. Die Materialwerte sind Modellannahmen. Das Werkzeug berechnet den RSSI des stärksten APs. Mehrwegeausbreitung, SINR, Kanalinterferenz und Durchsatz liegen außerhalb dieses Modells.

## Reale Messdaten auswerten

Im Projektverzeichnis ausführen. Im Container `python` verwenden, in PowerShell den Interpreter aus `.venv` wie oben.

```text
python -m wlan.campusrssi
```

Der Import lädt `nodeloc_ss.csv` aus einem fest referenzierten CampusRSSI-Commit. Bei vorhandener Quelldatei ist `--source pfad/zur/nodeloc_ss.csv` verfügbar. Der Import bildet den Median der beobachteten RSSI-Werte je AP und Empfangsposition und filtert Positionen außerhalb des digitalisierten Grundrisses. Der Split hält vollständige 2,4 m × 2,4 m große Blöcke zurück. Das Notebook vergleicht die Modellfehler vor und nach Kalibrierung auf denselben Testdaten.

Die Wandsegmente in `data/campusrssi.json` wurden aus der High-Obs-Abbildung näherungsweise digitalisiert. Dicken, Materialdämpfungen und Sendeleistung sind Annahmen, und bewegliche Hindernisse aus der Skizze sind nicht modelliert. Die Messkampagne lief bei 2,4 GHz. Quelle und Zuordnung der AP-Koordinaten stammen von Yoon et al. und You et al. [CampusRSSI-Repository](https://github.com/jinyi-yoon/CampusRSSI/tree/ebec1ee0c5662d95f37d073101cedbd82b57f568) · [Datensatzpublikation](https://doi.org/10.1109/PerComWorkshops65533.2025.00167)

Für eigene Messungen im Notebook `VALIDATION_PLAN` und `MEASUREMENT_FILE` setzen. Das CSV-Format lautet `x_m,y_m,ap,band_ghz,rssi_dbm,split`. Erlaubte Bänder sind `2.4` und `5`. `ap` verweist auf den AP-Namen im Grundriss. Verwende `calibration` oder `test` konsistent je Position und lasse nicht empfangene Werte aus. Erfasse RSSI je BSSID an bekannten Positionen und bei dokumentierter Sendeleistung. Ein Median aus mehreren Messungen pro Position reduziert kurzfristige Schwankungen.

## MPI-Benchmark wiederholen

Im Projektverzeichnis oder im Terminal des Jupyter-Containers unter `/workspace/WLAN-Abdeckung` ausführen. Bei Open MPI `--oversubscribe` ergänzen, falls der Container weniger Slots bereitstellt.

```sh
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
python -m wlan.benchmark --repeats 7 --output ergebnisse/benchmark-seq.csv
for p in 1 2 4; do
  mpiexec -n "$p" python -m mpi4py -m wlan.benchmark --mpi --repeats 7 --output "ergebnisse/benchmark-mpi-$p.csv"
done
```

Für Windows AMD64 mit Intel MPI funktioniert der lokale Start aus dem Projektverzeichnis so. [mpi4py-Installationsanleitung](https://mpi4py.github.io/mpi4py/stable/html/install.html)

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

Der Benchmark verwendet standardmäßig die Multi-Wall-Simulation bei 5 GHz und dieselbe vollständige Suche für alle Prozesszahlen. Er misst die beiden Phasen einschließlich Ergebnisaustausch und ihre gemeinsame Laufzeit. Grid-Erzeugung, Prozessstart, Warmlauf und Dateiausgabe liegen außerhalb der Messung. Die letzten Notebook-Zellen prüfen übereinstimmende Kandidatenauswahl und Zielfunktionswert und berechnen Speedup und parallele Effizienz je Problemgröße.

## Grundlagen

- [ITU-R P.525-5 zur Freiraumdämpfung](https://www.itu.int/rec/R-REC-P.525-5-202411-I/en)
- [ITU-R P.1238-13 zu Ausbreitungsmodellen in Gebäuden](https://www.itu.int/rec/R-REC-P.1238-13-202509-I/en)
- [mpi4py-Tutorial zu kollektiven Operationen](https://mpi4py.github.io/mpi4py/stable/html/tutorial.html)
