Superseded API scripts, kept for the record.
The CFPB search API omits complaint text and returned HTTP 403 after ~770 rapid requests,
so the dataset is built from the official bulk file instead (../01_build_dataset.py).
The metadata pull (data/raw/chunks/) is used as a cross-check of complaint IDs.
