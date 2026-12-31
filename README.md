# ClipCue
**Offline subtitle clip-prep, from transcript search to an editor-ready SRT.**

Find useful ranges in a transcript you have permission to edit. ClipCue reads local SRT and WebVTT files, searches literal words and phrases, suggests 60–120-second excerpts, and exports captions with their timing rebased to the chosen range.

No media downloads, network, external API, accounts, model, FFmpeg, or runtime packages. The included workshop transcript is synthetic, not a recording or client project.

## Requirements
Python 3.10+ (standard library). Use the source directory directly; no installation is needed.
Optional: install locally with `python -m pip install .` if the build tools are available, then use `clipcue` in place of `python -m clipcue`.

## Quick start
```bash
python -m clipcue inspect examples/workshop.srt
python -m clipcue search examples/workshop.srt -k hook -k "clear captions"
python -m clipcue suggest examples/workshop.srt -k hook -k caption --min 60 --max 90
python -m clipcue export examples/workshop.srt --start 00:00:00,000 --end 00:01:15,000 -o my-clip.srt
python -m clipcue inspect my-clip.srt
```

![Actual command output](docs/cli-preview.png)

### Commands

| Command | Purpose |
|---|---|
| `inspect INPUT [--json]` | Format, cue count, duration, overlaps, sorting warnings |
| `search INPUT -k WORD [-k PHRASE] [--all] [--json]` | Literal Unicode case-insensitive matches inside cues; `--all` requires each term in a single cue |
| `suggest INPUT -k WORD [--min 60] [--max 120] [--limit 5] [--json]` | Rank cue-boundary ranges, then select non-overlapping candidates |
| `export INPUT --start TIMESTAMP --end TIMESTAMP -o OUTPUT.srt [--plain]` | Trim intersecting cue intervals, rebase to clip time, and write numbered SRT; never overwrite an existing file |

Use repeated `-k` for alternative terms. Search results and candidates contain the matching timestamps and a text preview. A search with no hits succeeds with an empty result; invalid input, malformed blocks, invalid ranges and file errors return exit code 2.

## Candidate ranking

Candidate endpoints come from subtitle boundaries. The scoring formula is openly defined: 3 × distinct matching keywords + 2 × matching cues + a coverage bonus of 0–10, based on union duration of captioned intervals inside the window. The system uses string matching, not machine learning or editorial judgment. It selects greedily by score, then tie-breaks by hit count, coverage and duration; overlapping alternatives are omitted. Incoming overlapping captions can intersect a suggested boundary, and export clips their timing safely.

A score is **not a prediction of engagement**, a rights check, or proof that the clip tells a complete story. Listen to the source, assess context, check rights, and adjust the range in your video editor.

## Export workflow
1. Pick a candidate and review the corresponding authorized source recording in your editor.
2. Cut the video at the same absolute timestamps.
3. Run `export` for that exact range. Cues intersecting either endpoint are clipped, and the first timeline begins at zero (the first cue may start later if the source has silence).
4. Import the generated SRT into the editor. Inspect captions and playback.
5. Preserve any source credit and permissions.

Input is UTF-8 with optional BOM. SRT uses hours, minutes, seconds and milliseconds; VTT also permits minutes/seconds-only. Dot and comma milliseconds are accepted. CRLF and multiline cue text are supported. VTT presentation settings, metadata, NOTE, STYLE and REGION are not exported. By default cue text and supported source markup are preserved; `--plain` removes known caption tags and collapses whitespace. This is not a browser markup sanitizer. If you need exact styling or regions, keep your original VTT.

The tool intentionally does not transcribe media, download videos, edit the audio/video, access social platforms, or verify rights in source assets. Missing, malformed or empty subtitles produce clear errors rather than invented cues. No input file is changed.

## Test
```bash
python -m unittest discover -s tests -v
```
The suite includes timestamps, SRT/VTT/BOM/CRLF, malformed input, Unicode matching, overlap and boundary checks, deterministic candidate ranking, source protection, and end-to-end CLI tests.

## Project structure
- `clipcue/core.py` — parser, timestamp model, matching, ranking, interval computation and export
- `clipcue/__main__.py` — CLI, JSON output and errors
- `examples/` — two equivalent synthetic tracks; no real speaker or recording
- `tests/` — test suite
- `docs/` — real CLI demonstration and preview

Independent educational software portfolio sample. MIT license.
