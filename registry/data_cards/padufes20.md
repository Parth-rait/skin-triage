# Data card: padufes20 (PAD-UFES-20)

Status: **have** (zip staged and tested; tar built and verified, Task 7).
Tar: `/scratch/$USER/triage/tars/padufes20.tar`, 3,593,349,120 bytes, sha256 `4301f991e8646f70f372698944baf58e60426e0fdd79d0b90f51c2662ac570c5`
(recorded in `registry/checksums/padufes20.tar.sha256`). Built and verified by Slurm job 23155. The tar holds the Mendeley zip unchanged.

## Version and source
- PAD-UFES-20 (title on the Mendeley page: "PAD-UFES-20: a skin lesion dataset composed of patient data and clinical images collected from smartphones"). Version 1, publication date 7 July 2020 (per the Mendeley page, as fetched by a summary tool; not in the static curl copy). Record: `https://data.mendeley.com/datasets/zr7vgbcyr2/1`. DOI 10.17632/zr7vgbcyr2.1 as recorded in `registry/data_access.md`; the static curl copy of the page does not contain the DOI string, so a person must confirm it in a browser.
- Download: the Mendeley public API "Download All" route (`https://data.mendeley.com/public-api/zip/zr7vgbcyr2/download/1`), fetched on the login node by `slurm/fetch_padufes20.sh`.
- Raw file and sha256: `configs/datasets.yaml` (dataset `padufes20`) and `registry/checksums/raw_archives.sha256`.
- Citation: **not verified.** The "Pacheco et al., Data in Brief 2020" attribution in `registry/data_access.md` has not been checked against a primary source. Do not cite it until a person does.

## Licence (not quotable from a curl copy)
- The Mendeley dataset page (`https://data.mendeley.com/datasets/zr7vgbcyr2/1`) was fetched on the login node with curl on 20 December 2026 (`~/skin-triage-run/task7/licence/mendeley.html`). The page is rendered by JavaScript, and its static HTML does not contain the licence line. The Mendeley public API returned HTTP 502 the same day, so **no licence sentence can be quoted from a curl copy.**
- A summary fetch (not byte-exact) reported the licence as **CC BY 4.0**. Treat that as unconfirmed until a person opens the page in a browser, reads the Licence heading, and quotes it here with the date read.

## Who may use it
- Attribution required (CC BY 4.0). Commercial use is not restricted by the licence.
- The project's own scope (non-commercial research) is for the supervisor to confirm. This card does not decide it.

## May it go to an outside service?
**No.** Project rule: no medical image is sent to any outside LLM or service.

## Counts
- Outer zip: 3 nested image zips (`images/imgs_part_1.zip`, `imgs_part_2.zip`, `imgs_part_3.zip`) and `metadata.csv`.
- PNG images: **2,298** in the nested zips (911 + 659 + 728). Source: Slurm job 23120 (nested zip test and counts; all nested zips pass the test). Job 23155 does not count PNGs because the nested zips are not opened there.
- `metadata.csv` rows: **2,298** (job 23155, log `~/skin-triage-run/task7/logs/build_tars2-23155.out`). The header has 26 columns, including `patient_id`, `lesion_id`, `img_id`, `diagnostic` (NEV, BCC, ACK, ...) and `fitspatrick`.

## Tone scale
The metadata column is spelled `fitspatrick` and holds Fitzpatrick values (samples 3.0 and blank). The scale is **fitzpatrick_I_VI** (VI = dark). The value range and missing rate were not counted in Task 7.

## Known problems
1. **Column name.** The Fitzpatrick column is spelled `fitspatrick`. The name is kept as it is. Task 8 maps it.
2. **Raw diagnosis codes.** The `diagnostic` column uses codes (for example NEV, BCC, ACK). They are carried raw. Task 8 harmonises.
3. **Patient structure.** Several images can share a patient (`patient_id`) and a lesion (`lesion_id`). Grouping is by patient (Task 9).
4. **Smartphone images.** The images are clinical smartphone photographs, not dermoscopy. Task 11 scope and quality checks apply.
5. **Possible cross-dataset duplicates.** Deduplication is Task 9.
