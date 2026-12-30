# Pictures

| File | What it is for |
| --- | --- |
| `hero-light.svg`, `hero-dark.svg` | The picture at the top of the [README](../../README.md), for a light and for a dark page |
| `social.png` | The picture that is shown where a link to the repository is shared, 1280 x 640. The owner uploads it in the settings of the repository, under "Social preview" |
| `social.svg` | The source of `social.png` |
| `signal-desk.gif` | A few seconds of a film about a private page, see [Signal Desk](../../README.md#signal-desk). It was recorded there, and nothing in this repository can draw it. Its prices are from the U.S. Energy Information Administration. The [film with sound](https://ziyadahh.github.io/signal-engine/desk/) has a voice and music made by machine |

Nothing in the first four is typed in. [`src/draw.py`](src/draw.py) runs
[`examples/planted_leak.py`](../../examples/planted_leak.py), asks the detector what it finds,
and writes them. The first command makes the three SVG files, the second one `social.png` as well:

```sh
python docs/assets/src/draw.py
python docs/assets/src/draw.py --png FONTS
```

A test draws the SVG files again and compares them with the ones here, so a change of the
example cannot leave an old picture behind.

`--png` needs a browser of the Chrome family and a folder with two font files. Both fonts are
under the SIL Open Font License 1.1, and both files are in the folder `files` of a package on npm:

| Font | Package | File |
| --- | --- | --- |
| Atkinson Hyperlegible Next | `@fontsource-variable/atkinson-hyperlegible-next` | `atkinson-hyperlegible-next-latin-wght-normal.woff2` |
| Source Serif 4 | `@fontsource-variable/source-serif-4` | `source-serif-4-latin-wght-normal.woff2` |
