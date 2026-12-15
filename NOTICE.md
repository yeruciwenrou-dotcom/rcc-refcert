# Notice

The source code in this repository is released under the [MIT License](LICENSE). Citation
metadata for the software, RCC paper and example datasets are provided in
[`CITATION.cff`](CITATION.cff).

## IBM Vigo measurement counts

Timothy Proctor, Kenneth Rudinger, Erik Nielsen, Kevin Young and Robin
Blume-Kohout published the counts in *Measuring the Capabilities of Quantum
Computers* (2021). The data are licensed under [Creative Commons Attribution
4.0 International](https://creativecommons.org/licenses/by/4.0/).
[Original dataset](https://doi.org/10.5281/zenodo.5197499) ·
[Associated paper](https://doi.org/10.1038/s41567-021-01409-7) ·
[License text](LICENSES/CC-BY-4.0.txt)

The [packaged histogram](src/rcc_refcert/workflows/data/ibm_vigo_counts.json)
transcribes the 12 nonzero outcome-count pairs on line 4 (including the
header) of `supplement/data/ibmq_vigo/11_06_19/data/dataset.txt`. It
preserves the bit strings and counts printed in that pyGSTi record. RCC
RefCert supplies a [qubit layout](src/rcc_refcert/workflows/data/ibm_vigo_layout.json)
and [source metadata](src/rcc_refcert/workflows/data/ibm_vigo_source.json) for
the JSON conversion.

## IBM Osaka pc001 counts

Gábor Drótos and Abdelmalek Taoutioui published *Raw counts from prepare-and-measure
experiments implemented on quantum processors* (2024) on Zenodo (v1) under
[Creative Commons Attribution 4.0 International](https://creativecommons.org/licenses/by/4.0/).
[Original dataset](https://doi.org/10.5281/zenodo.10723401) ·
[Associated paper](https://doi.org/10.1088/1367-2630/ad4e5c) ·
[License text](LICENSES/CC-BY-4.0.txt)

The [pc001 CSV](examples/data/pm_umbrella_prepcert_counts_pc001.csv) is the
unchanged file from the authors' archive. The `pc001` row in their
`metadata_and_results.pdf` identifies qubit 7 on `ibm_osaka`.
The [Osaka example](examples/osaka_pc001.py)
selects `x=1` and `x=2` at `y=1`, groups counts by binary outcome and compares
the two observed frequencies.

## Delft Bell reader

Bas Hensen et al. published *Loophole-free Bell-inequality violation using
electron spins separated by 1.3 kilometres* (2015) on 4TU.ResearchData.
[Original dataset](https://doi.org/10.4121/uuid:6e19e9b2-4a2d-40b5-8dd3-a660bf3c0a31) ·
[Associated paper](https://doi.org/10.1038/nature15759)

The [reader](docs/REPLAY_RESEARCH_INPUTS.md#delft-bell-counts) in the source
distribution takes the original `data.zip` downloaded from 4TU. It applies
the detector windows and trial selection
rules in the authors' `bell_open_data_analysis_example.py` to
`bell_open_data.txt`.

## Baihua and Shenglian measurements

HongZheng Liu and Jianqun Cheng recorded the measurements on the Quafu
superconducting processors at the Beijing Academy of Quantum Information
Sciences. The [Baihua](https://doi.org/10.5281/zenodo.25215730) and
[Shenglian](https://doi.org/10.5281/zenodo.25215737) datasets (version 1.0.0)
are distributed separately from RefCert. Each dataset documents the
licenses for the authors' data and scripts and identifies third-party
materials.
