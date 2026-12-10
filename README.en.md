# ai-watermark-eraser

[한국어](README.md) · **English**

[![Demo](https://img.shields.io/badge/demo-open-2ea44f?style=flat-square)](https://jmni817.github.io/ai-watermark-eraser/)
[![Visitors](https://hits.sh/github.com/jmni817/ai-watermark-eraser.svg?style=flat-square&label=visitors&color=4c7a9b)](https://hits.sh/github.com/jmni817/ai-watermark-eraser/)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue?style=flat-square)](LICENSE)

**Removes AI tags from photos and text**

Photos made or edited with AI carry metadata that says so: C2PA Content Credentials, `DigitalSourceType` in EXIF/XMP, Stable Diffusion prompts and the like. Text written by AI sometimes contains invisible Unicode characters. ai-watermark-eraser strips these traces **inside your phone's browser**. Photos are never uploaded to a server.

- Demo: https://jmni817.github.io/ai-watermark-eraser/ (the interface defaults to Korean; pick English from the language menu at the top)
- Based on: [ivanusto/unmark-web](https://github.com/ivanusto/unmark-web) (MIT)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshot-mobile-ko-dark.png">
  <img alt="ai-watermark-eraser on an iPhone-sized screen, in Korean. At the top are the service name and language menu, then a note that files never leave the device, the Photos & files / Text / Inspector tabs, the tap-to-choose-a-photo area and the keep-colour-profile (ICC) option." src="docs/screenshot-mobile-ko-light.png" width="320">
</picture>

## Features

| Input | What it does |
| --- | --- |
| Photos (JPG, PNG, WebP, HEIC, AVIF and more) | Removes metadata blocks such as C2PA, EXIF, XMP and PNG text chunks. Pixels are not re-encoded, so quality is unchanged. |
| Text | Cleans out invisible Unicode such as zero-width and bidi control characters, and look-alike spaces. Characters that matter, such as emoji joiners and Hangul fillers, are kept. |
| Inspector | Shows which kinds of AI traces remain in a file or text. |
| Video and audio (MP4, MOV, MP3, WAV and more) | Removes metadata only; frames and samples are untouched. |

**What it cannot remove**: watermarks embedded in the image pixels themselves (SynthID and similar) and visible logo watermarks are not metadata, so this tool does not remove them. The Inspector tab reports these limits separately instead of hiding them.

## How to use

1. Open the demo page on your phone.
2. In the **Photos & files** tab, tap the drop area and choose a photo.
3. When it is done, tap **Save to Photos / Share** to save it to your gallery. In browsers without that button, tap **Download** instead.

## What changed from upstream

The engine from [ivanusto/unmark-web](https://github.com/ivanusto/unmark-web) is the base. The following was changed for Korean users and mobile use:

- **Korean language**: all 230 interface strings are translated, and Korean is the default language. The upstream test that every locale has the same keys still passes.
- **Mobile-first layout**: the Photos tab, the one used most, is now the first screen. Tabs and buttons are sized for thumbs (at least 44px), and there is no horizontal scrolling even at 320px wide. Korean text wraps at word boundaries with `word-break: keep-all`.
- **Accessibility-first design**: the interface was rebuilt around low-vision use. See [Accessibility](#accessibility).
- **Save straight to Photos**: the Web Share API opens the share sheet so a cleaned photo can go straight to the gallery without passing through the Downloads folder.
- **Keep colour profile option**: iPhone Display P3 photos lose colour when their ICC profile is removed. A new option, on by default, keeps ICC profiles that carry no AI marker. The engine's default behaviour is unchanged, so the parity tests against upstream still pass.
- **Korean sentence splitting**: upstream's writing-style analysis splits sentences before capital letters. Hangul has none, so a whole paragraph would count as one sentence. An added option, on for this site, also splits before Hangul. The engine's default behaviour still matches upstream.
- **Windows local server fix**: on Windows machines whose registry maps `.js` to `text/plain`, the scripts would not run. Fixed in `serve_local.py`.

## Accessibility

The default screen is meant to work for low-vision users without changing any setting.

- **Always high contrast**: text is at least 7:1 (WCAG AAA) in both the light and dark screens, and the borders of buttons and fields are at least 4.5:1.
- **No reliance on colour**: states and types are shown with words, icon shape, border style (solid, dashed, dotted, double), fill and underline. The page works the same in greyscale.
- **Atkinson Hyperlegible**: a typeface designed to keep similar letters apart. It is served from this site, so there are still no third-party requests. It has no Hangul, so Korean uses the device's font (Apple SD Gothic Neo, Noto Sans KR or Malgun Gothic).
- **Large type and zoom**: the smallest text is 16px and follows the browser's font-size setting. On narrow or zoomed screens the Inspector tables turn into vertical lists.
- **Keyboard and screen reader**: everything works from the keyboard, with a thick double ring around the current control. Results and errors are announced to screen readers.
- **Enough time**: messages stay for 10 seconds, and warnings stay until closed.

`tests/test_theme_contrast.py` and `tests/test_accessibility.py` check rules such as contrast, type size and focus rings.

## Structure

A static website with no build step (HTML, CSS and plain JavaScript).

```
index.html            page
css/app.css           styles (high-contrast colours, mobile layout)
fonts/                Atkinson Hyperlegible and its licence
js/i18n.js            interface strings (ko, en, zh-Hant, zh-Hans)
js/app.js             page behaviour, save/share
js/engine.js          starts the Web Worker
js/worker.js          the Web Worker
js/engine_ops.js      jobs that run inside the worker
js/image_meta.js      photo metadata removal (JS port of upstream's Python)
js/layer_a.js         invisible Unicode removal
js/av_meta.js         video and audio metadata removal
serve_local.py        local development server
tests/                upstream parity, locale key and accessibility tests
```

A photo is read from its `File` object into a byte array, and the tool walks the container structure (JPEG segments, PNG chunks, RIFF chunks, ISOBMFF boxes), cutting out only the metadata blocks. Nothing is redrawn on a canvas, so the pixel data is identical to the original.

## Running locally

```bash
python serve_local.py
```

Open `http://127.0.0.1:8766` in a browser. Opening `index.html` directly also works.

Tests:

```bash
pip install -r requirements-dev.txt
git clone https://github.com/guillaumemeyer/watermarks-remover upstream
WATERMARKS_UPSTREAM_DIR="$PWD/upstream" pytest tests/ -q
```

## Roadmap

- Check save-to-Photos and HEIC handling on real iPhone and Galaxy devices
- Wrap it with Capacitor and release Android and iOS apps

## Credits and license

This project is based on [ivanusto/unmark-web](https://github.com/ivanusto/unmark-web) (MIT), whose engine ports the rules of [guillaumemeyer/watermarks-remover](https://github.com/guillaumemeyer/watermarks-remover) (MIT) to JavaScript. It is not affiliated with either project.

- License: [MIT](LICENSE). The original authors' copyright notices are kept in [LICENSE](LICENSE) and [NOTICE](NOTICE).
- Typeface: [Atkinson Hyperlegible](https://www.brailleinstitute.org/freefont/), Braille Institute of America ([SIL Open Font License 1.1](fonts/OFL.txt))
- Upstream README (detailed description of the features and engine): [README.upstream.md](README.upstream.md) · [繁體中文](README.upstream.zh-TW.md)
