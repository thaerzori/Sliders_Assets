# Cubuzzle picture library

Upload PNG or JPEG files directly to [Incoming](Incoming/) on main. Keep each filename unique, including its base name. The [workflow](https://github.com/thaerzori/Sliders_Assets/actions/workflows/cubuzzle.yml) checks the library and moves each picture into Levels. Wait for the classification commit before using the new paths. The original Sliders files remain at the repository root.

[Ranked pictures and board scores](Reports/README.md) · [Manifest](manifest.json) · [Raw measurements](Reports/difficulty-scores.json)

## How to read the results

The analyzer uses the upright center square, taking the primary frame of multi-picture JPEG files. The stored bytes stay unchanged. At 4×4, 5×5 and 6×6 it estimates visual ambiguity from tile similarity (30%), self-similarity after rotation (20%), color overlap (15%), low contrast (15%), ambiguous joins (10%) and repeated texture (10%). It averages raw scores across grids before scaling. The fixed raw anchors 20, 35, 41, 48 and 70 map to 1, 25, 50, 75 and 100 based on the initial 31 pictures. New uploads do not change these anchors.

Easy covers 1–25, Moderate 26–50, Hard 51–75 and Expert 76–100. Treat these as estimates. Object recognition, distractor faces and player experience can change actual difficulty.

## Adjusting a rating

Use the ID from the manifest in overrides.json. For example, `{"beach-day":{"complexity":32}}` moves that image to Moderate on the next run. Remove its entry to restore automatic scoring. The board scores remain estimates. Set enabled explicitly to false or true to disable or restore a picture. Remove any override when deleting a picture. Paths are relative to Cubuzzle. Use IDs for references because paths can change.

## Troubleshooting

Check the Actions log for duplicate IDs, duplicate content, broken files or unsupported formats. Correct the upload and rerun. Images over 50 megapixels are rejected. The workflow only commits after the entire batch succeeds. A manual run on main refreshes all scores.

For local testing in an isolated Python 3.12 environment, from the repository root run

```sh
python -m pip install -r Cubuzzle/requirements.txt
python -B -m unittest discover -s Cubuzzle/scripts
python -B Cubuzzle/scripts/analyze.py
```

The last command reorganizes the local Cubuzzle pictures.
