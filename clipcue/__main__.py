from __future__ import annotations
import argparse, json, sys
from pathlib import Path
from .core import SubtitleError, read_track, search, suggest, parse_stamp, clip, render_srt, format_stamp
from . import __version__


def output_json(obj):
    print(json.dumps(obj,ensure_ascii=False,indent=2))


def main(argv=None):
    p=argparse.ArgumentParser(prog='clipcue',description='Offline subtitle clip-prep for authorized source material.')
    p.add_argument('--version',action='version',version=__version__)
    sub=p.add_subparsers(dest='action',required=True)
    i=sub.add_parser('inspect',help='Check and summarize a subtitle file')
    i.add_argument('input',type=Path)
    i.add_argument('--json',action='store_true')
    q=sub.add_parser('search',help='Find literal keywords/phrases (Unicode case-insensitive)')
    q.add_argument('input',type=Path)
    q.add_argument('-k','--keyword',action='append',required=True)
    q.add_argument('--all',action='store_true',help='Require every keyword in the same cue')
    q.add_argument('--json',action='store_true')
    s=sub.add_parser('suggest',help='Rank non-overlapping 60–120-second keyword-based ranges')
    s.add_argument('input',type=Path)
    s.add_argument('-k','--keyword',action='append',required=True)
    s.add_argument('--min',type=int,default=60)
    s.add_argument('--max',type=int,default=120)
    s.add_argument('--limit',type=int,default=5)
    s.add_argument('--json',action='store_true')
    e=sub.add_parser('export',help='Rebase selected range into a clean SRT')
    e.add_argument('input',type=Path);e.add_argument('--start',required=True);e.add_argument('--end',required=True)
    e.add_argument('-o','--output',required=True,type=Path)
    e.add_argument('--plain',action='store_true',help='Strip known inline caption markup and collapse whitespace')
    args=p.parse_args(argv)
    try:
        track=read_track(args.input)
        if args.action=='inspect':
            data=track.summary()
            if args.json: output_json(data)
            else:
                print(f"{data['format'].upper()} | {data['cues']} cues | duration {data['duration']} | {data['overlaps']} overlaps")
                for msg in data['warnings']: print('WARNING:',msg,file=sys.stderr)
        elif args.action=='search':
            matches=search(track,args.keyword,args.all)
            if args.json: output_json(matches)
            else:
                print(f'{len(matches)} matching cues')
                for x in matches: print(f"{x['start']} → {x['end']} | {x['text'].replace(chr(10),' ')}")
        elif args.action=='suggest':
            cs=suggest(track,args.keyword,min_seconds=args.min,max_seconds=args.max,limit=args.limit)
            if args.json: output_json([x.to_dict() for x in cs])
            else:
                print(f'{len(cs)} non-overlapping candidate ranges (review source before cutting)')
                for n,x in enumerate(cs,1):
                    print(f"{n}. {format_stamp(x.start)} → {format_stamp(x.end)} | {(x.end-x.start)/1000:.1f}s | score {x.score} | {', '.join(x.terms)}\n   {x.preview}")
        else:
            if args.output.suffix.lower()!='.srt':
                raise SubtitleError('output file must have .srt extension')
            if args.output.resolve()==args.input.resolve():
                raise SubtitleError('refusing to overwrite source subtitle')
            selected=clip(track,parse_stamp(args.start),parse_stamp(args.end))
            text=render_srt(selected,strip_markup=args.plain)
            if not text.strip(): raise SubtitleError('no text remains after markup removal')
            with args.output.open('x',encoding='utf-8',newline='\n') as f: f.write(text)
            print(f"Exported {len(selected.cues)} cue(s) to {args.output}")
        return 0
    except (OSError,SubtitleError) as e:
        print(f'clipcue: {e}',file=sys.stderr)
        return 2


if __name__=='__main__':
    raise SystemExit(main())
