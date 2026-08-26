# LUT drop folder

Put `.cube` LUTs here and reference them by **name** (the filename without its extension):

```python
ColorGrade().execute({"input_path": "clip.mp4", "output_path": "graded.mp4",
                      "lut": "kodak_2383", "intensity": 0.7})
```

`color_grade` resolves the name from this folder, or from `LUT_LIBRARY_DIR` if that env var
is set. `intensity` blends the graded result against the original (0 = untouched, 1 = full),
which is how you dial a strong film LUT back to something usable.

This mirrors the `music_library/` and `sfx_library/` drop-folder pattern. The folder is
gitignored apart from this file — LUTs are large and licence-bound, so they are not vendored.

## Where to get LUTs

- **EditorHub Film LUT Library** — 50 `.cube` looks (Portra, Kodachrome, Velvia, the Kodak
  2383 print stock), **MIT licensed**, free for any use.
- **FilterGrade** and **CinePacks** publish free cinematic sample packs.

Check the licence before shipping anything commercially — a LUT is a creative work and not
all "free" packs permit redistribution.

## Notes

- A LUT built for log footage (S-Log3, C-Log, V-Log) will look wrong on already-graded
  footage. Match the LUT to the source, or drop `intensity` to ~0.3.
- Grading is currently a **post-pass** over a rendered file. To grade per scene, run
  `color_grade` on each clip before composition rather than on the final render.
