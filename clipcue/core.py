from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re
import html
import unicodedata

class SubtitleError(ValueError):
    """A subtitle or range is invalid."""

# Full timestamp with optional hours, always milliseconds.
STAMP = re.compile(r"(?:(\d{2,}):)?([0-5]\d):([0-5]\d)[,.](\d{3})\Z")
RANGE = re.compile(r"(?P<start>\S+)\s+-->\s+(?P<end>\S+)(?:\s+.*)?\Z")
TAG = re.compile(r"<(?:/?(?:b|i|u|c|ruby|rt|v|lang|font)(?:[.\s][^<>]*)?|\d{2}:\d{2}(?::\d{2})?\.\d{3})>", re.IGNORECASE)
SPACE = re.compile(r"\s+")


def parse_stamp(value: str, *, short: bool = True) -> int:
    """Parse HH:MM:SS,mmm or WebVTT MM:SS.mmm into integer milliseconds."""
    m = STAMP.fullmatch(value.strip())
    if not m or (not short and m.group(1) is None):
        raise SubtitleError(f"invalid timestamp: {value!r}")
    h, minute, sec, ms = m.groups()
    return ((int(h or '0') * 60 + int(minute)) * 60 + int(sec)) * 1000 + int(ms)


def format_stamp(ms: int, sep: str = ',') -> str:
    if not isinstance(ms, int) or ms < 0:
        raise SubtitleError("timestamp must be non-negative integer milliseconds")
    hours, rem = divmod(ms, 3600000)
    minutes, rem = divmod(rem, 60000)
    seconds, rem = divmod(rem, 1000)
    return f"{hours:02}:{minutes:02}:{seconds:02}{sep}{rem:03}"


def plain(text: str) -> str:
    return SPACE.sub(' ', html.unescape(TAG.sub('', text))).strip()


@dataclass(frozen=True, slots=True)
class Cue:
    start: int
    end: int
    text: str
    label: str = ""

    def __post_init__(self):
        if self.start < 0 or self.end <= self.start:
            raise SubtitleError("cue end must be later than its non-negative start")
        if not self.text.strip():
            raise SubtitleError("cue has no text")

    def to_dict(self):
        return dict(start=format_stamp(self.start), end=format_stamp(self.end),
                    duration_ms=self.end-self.start, text=self.text, label=self.label)


@dataclass(frozen=True, slots=True)
class Track:
    cues: tuple[Cue, ...]
    format: str
    warnings: tuple[str, ...] = ()

    @property
    def duration(self) -> int:
        return max((c.end for c in self.cues), default=0)

    def summary(self):
        overlaps = 0
        latest = 0
        for c in self.cues:
            overlaps += int(c.start < latest)
            latest=max(latest,c.end)
        return dict(format=self.format, cues=len(self.cues), duration=format_stamp(self.duration),
                    overlaps=overlaps, warnings=list(self.warnings))


def parse_subtitles(text: str, kind: str | None = None) -> Track:
    """Read a complete SRT or WebVTT. Invalid blocks fail with block location.

    WebVTT NOTE, STYLE, REGION and header metadata are skipped; cue identifiers
    and presentation settings are not retained in SRT exports.
    """
    text = text.lstrip('\ufeff').replace('\r\n','\n').replace('\r','\n')
    if not text.strip():
        raise SubtitleError("subtitle is empty")
    detected = "vtt" if re.match(r"WEBVTT(?:[ \t][^\n]*)?(?:\n|$)", text) else "srt"
    kind = kind or detected
    if kind not in ("srt","vtt"):
        raise SubtitleError("format must be srt or vtt")
    if kind != detected:
        raise SubtitleError("file content does not match expected subtitle format")
    blocks = re.split(r"\n[ \t]*\n+", text.strip('\n'))
    if kind == 'vtt':
        if "-->" in blocks[0]:
            raise SubtitleError("WebVTT header must be followed by a blank line")
        blocks = blocks[1:]
    cues = []
    warnings = []
    for bi, block in enumerate(blocks, start=2 if kind=='vtt' else 1):
        ls = block.split('\n')
        if kind=='vtt' and re.fullmatch(r"(?:NOTE(?:[ \t].*)?|STYLE|REGION)", ls[0]):
            continue
        label = ""
        if '-->' not in ls[0]:
            label = ls.pop(0).strip()
        if not ls:
            raise SubtitleError(f"block {bi}: missing timing")
        match = RANGE.fullmatch(ls[0].strip())
        if not match:
            raise SubtitleError(f"block {bi}: invalid cue timing line")
        try:
            a = parse_stamp(match['start'], short=kind=='vtt')
            b = parse_stamp(match['end'], short=kind=='vtt')
            if '-->' in '\n'.join(ls[1:]):
                raise SubtitleError("unexpected timing inside cue text; blank separator missing")
            cues.append(Cue(a,b,'\n'.join(ls[1:]).strip(),label))
        except SubtitleError as e:
            raise SubtitleError(f"block {bi}: {e}") from e
    if not cues:
        raise SubtitleError("no subtitle cues found")
    if any(cues[i].start < cues[i-1].start for i in range(1,len(cues))):
        warnings.append("cues were out of chronological order and were sorted")
    cues.sort(key=lambda c: (c.start,c.end))
    return Track(tuple(cues),kind,tuple(warnings))


def read_track(path: Path | str) -> Track:
    p = Path(path)
    kind = p.suffix.lower().lstrip('.')
    if kind not in ('vtt','srt'):
        raise SubtitleError("input file must have .srt or .vtt extension")
    try:
        return parse_subtitles(p.read_text(encoding='utf-8-sig'),kind)
    except UnicodeError as e:
        raise SubtitleError("subtitle must be UTF-8; convert encoding first") from e


def _search_key(text: str) -> str:
    """Compare equivalent Unicode spellings without rewriting the original cue."""
    # Order combining marks before case folding can turn one into a letter.
    decomposed = unicodedata.normalize('NFD', plain(text))
    return unicodedata.normalize('NFC', decomposed.casefold())


def terms(values: list[str] | tuple[str, ...]) -> tuple[str, ...]:
    keys = (_search_key(v) for v in values)
    result = tuple(dict.fromkeys(key for key in keys if key))
    if not result:
        raise SubtitleError("provide at least one non-empty keyword or phrase")
    return result


def matching(text: str, words: tuple[str,...]) -> tuple[str,...]:
    source = _search_key(text)
    return tuple(w for w in words if re.search(r'(?<!\w)'+re.escape(w)+r'(?!\w)',source))


def search(track: Track, queries: list[str], all_terms=False) -> list[dict]:
    words = terms(queries)
    result=[]
    for c in track.cues:
        found = matching(c.text,words)
        if found and (not all_terms or len(found)==len(words)):
            result.append(dict(**c.to_dict(), matches=list(found)))
    return result


@dataclass(frozen=True, slots=True)
class Candidate:
    start: int
    end: int
    score: int
    hit_cues: int
    terms: tuple[str,...]
    cue_count: int
    coverage_ms: int
    preview: str

    def to_dict(self):
        return dict(start=format_stamp(self.start),end=format_stamp(self.end),
                    duration_ms=self.end-self.start,score=self.score,hit_cues=self.hit_cues,
                    terms=list(self.terms),cue_count=self.cue_count,coverage_ms=self.coverage_ms,
                    preview=self.preview)


def coverage(cues: list[Cue], a: int, b: int) -> int:
    end=a
    total=0
    for c in cues:
        lo, hi=max(a,c.start),min(b,c.end)
        if hi > max(lo,end):
            total += hi-max(lo,end)
            end=max(end,hi)
    return total


def suggest(track: Track, queries: list[str], *, min_seconds=60, max_seconds=120,
            limit=5) -> list[Candidate]:
    """Rank complete-cue windows with keyword hits, nonoverlap and exact bounds.

    Score = 3 per distinct query + 2 per matching cue + integer coverage decile.
    No claim of virality, coherence, speaker identity or rights.
    """
    if not 60 <= min_seconds <= max_seconds <= 120:
        raise SubtitleError("candidate duration must be between 60 and 120 seconds")
    if not 1 <= limit <= 100:
        raise SubtitleError("limit must be 1–100")
    words=terms(queries)
    lo,hi=1000*min_seconds,1000*max_seconds
    allc=track.cues
    flags=[matching(c.text,words) for c in allc]
    candidates=[]
    # Each candidate starts and ends at cue boundaries, never crosses track end.
    # Precomputed cue hits and incremental count give O(n*k) over bounded windows.
    for i,c in enumerate(allc):
        a=c.start
        hits=0; found=set(); active=[]; merged_end=a; cov=0
        for j in range(i,len(allc)):
            q=allc[j]
            if q.start>=a+hi: break
            if q.end>a+hi: continue
            active.append(q)
            if flags[j]: hits+=1; found.update(flags[j])
            if q.end>max(q.start,merged_end):
                cov+=q.end-max(q.start,merged_end)
                merged_end=max(merged_end,q.end)
            b=merged_end
            span=b-a
            if span<lo or not hits: continue
            score=3*len(found)+2*hits+(10*cov//span)
            preview=plain(' '.join(x.text[:160] for x in active[:8]))[:160]
            candidates.append(Candidate(a,b,score,hits,tuple(sorted(found)),len(active),cov,preview))
    candidates.sort(key=lambda x:(-x.score,-x.hit_cues,-x.coverage_ms,x.end-x.start,x.start))
    selected=[]
    for x in candidates:
        if not any(x.start<y.end and y.start<x.end for y in selected):
            selected.append(x)
            if len(selected)==limit: break
    return selected


def clip(track: Track, start: int, end: int) -> Track:
    """Intersect cue intervals with [start,end), then rebase to zero."""
    if not 0 <= start < end <= track.duration:
        raise SubtitleError("clip range must be positive and inside subtitle duration")
    result=tuple(Cue(max(start,c.start)-start,min(end,c.end)-start,c.text)
                 for c in track.cues if c.start<end and c.end>start)
    if not result:
        raise SubtitleError("selected range contains no subtitle cues")
    return Track(result,'srt')


def render_srt(track: Track, *, strip_markup=False) -> str:
    blocks=[]
    for i,c in enumerate(track.cues,1):
        text=plain(c.text) if strip_markup else c.text
        if not text:
            continue
        blocks.append((c,text))
    return '\n\n'.join(f"{i}\n{format_stamp(c.start)} --> {format_stamp(c.end)}\n{text}"
                          for i,(c,text) in enumerate(blocks,1))+'\n'
