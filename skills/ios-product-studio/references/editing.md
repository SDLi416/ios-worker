# Edit on Windows, macOS or Linux

Install Node.js 22+ with npm on the editing host. Store the edit list on the intended media volume. The first render installs pinned Remotion packages locally and can download a headless browser. An installed compatible Chrome can be selected with `--browser-executable <path>`. Subsequent renders reuse the package cache next to the edit list. The renderer runs after the Mac session is closed and can work with downloaded footage while disconnected from the Worker.

Use the paths returned by `fetch`. Save a UTF-8 `edit.json` such as:

```json
{
  "title": "Counter Demo",
  "accent": "#66e2c0",
  "shots": [
    {"manifest":"shots/counter-scroll/TAKE_FOLDER/shot.json","in":0,"out":3,"caption":"Increment the counter"},
    {"manifest":"shots/counter-scroll/TAKE_FOLDER/shot.json","in":5,"out":8,"caption":"Explore the list"}
  ]
}
```

Trim points are seconds into each verified source. Omit `out` for the end of the take. Repeat a shot, reorder the array, or switch only its manifest to pick a retake. For narration set the optional top-level `voiceover` to a local WAV, MP3, M4A or AAC file. Match the voice track to the cut. The simctl footage supplies the screen track. Captions are per shot. Inspect framing and localized text in both layouts.

```text
python scripts/studio.py render --edit edit.json --layout portrait --out portrait.mp4
python scripts/studio.py render --edit edit.json --layout landscape --out landscape.mp4
```

The supplied compositions export H.264 at 30 fps in 1080×1920 and 1920×1080. Keep the footage, manifests, receipts and edit JSON together to rebuild. The generated `.studio-render` beside the edit holds rebuildable dependencies and cache. Store finished exports separately from this directory. Supply a new output name for each render.
