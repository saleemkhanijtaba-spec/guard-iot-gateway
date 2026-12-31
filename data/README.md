# Data
`proc/*.npz` holds arrival times: `t` (seconds from trace start), `w` (weight), `src` (sensor id).

| Trace | Source | Terms | In this repository |
|---|---|---|---|
| INTEL | [Intel Lab Data](http://db.csail.mit.edu/labdata/labdata.html) | use permitted by its owners, with acknowledgement | yes |
| MEDELLIN | [Gonzalez-Palacio et al., Data 8 (2023) 4](https://github.com/magonzalezudem/MDPI_LoRaWAN_Dataset_With_Environmental_Variables) | CC BY 4.0 | yes, timestamps and device ids only |
| MILAN, CAIRO, KYOTO | [CASAS](https://doi.org/10.5281/zenodo.15708568), read from [deep-casas](https://github.com/danielelic/deep-casas) | CC BY 4.0 | yes, timestamps and sensor ids only |
| AMPDS-E, AMPDS-W | AMPds2, Makonin et al., Sci. Data 3 (2016) 160037, Harvard Dataverse | check on Dataverse | **no, download it** |

Changes to the originals: timestamps were converted to seconds and sorted. The one-minute stamps of MEDELLIN were spread evenly inside each minute.

## Adding AMPds2
From the AMPds2 CSV files, save the header and the first 99,999 rows of the electricity meter B1E and the water meter WHW as

- `raw/ampds_elec_b1e_1.csv` (columns `unix_ts,V,I,f,DPF,APF,P,Pt,Q,Qt,S,St`)
- `raw/ampds_water_whw_1.csv` (columns `unix_ts,counter,avg_rate,inst_rate`)

then run `python3 code/prep.py`. This writes `proc/AMPDS-E.npz` and `proc/AMPDS-W.npz`.

## Rebuilding the other traces
From `code/`: `python3 prep_casas.py <deep-casas folder>` and `python3 prep_med.py <MEDELLIN csv>`.
