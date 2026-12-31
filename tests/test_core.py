import unittest
from pathlib import Path
from clipcue.core import *

class CoreTests(unittest.TestCase):
    def test_timestamps_integer_roundtrip(self):
        for n in [0,1,59001,3600000,360000000,123456789]:
            self.assertEqual(parse_stamp(format_stamp(n)), n)
            self.assertEqual(parse_stamp(format_stamp(n,'.')), n)
        self.assertEqual(parse_stamp('01:02.003'),62003)
    def test_invalid_timestamp(self):
        for s in ['00:60:00,000','-01:00:00,000','0:00:01,000','00:00:01,12','00:00:60.000','1:1.000','abc']:
            with self.subTest(s=s), self.assertRaises(SubtitleError): parse_stamp(s)
    def test_srt_bom_multiline_crlf(self):
        tr=parse_subtitles('\ufeff1\r\n00:00:02,000 --> 00:00:04,000\r\nHello\r\nworld\r\n')
        self.assertEqual(tr.cues[0].text,'Hello\nworld')
        self.assertEqual(tr.duration,4000)
    def test_vtt_metadata_settings(self):
        tr=parse_subtitles('WEBVTT\nLanguage: id\n\nNOTE test\nignore\n\nSTYLE\n::cue {}\n\nREGION\nid:one\n\nabc\n00:02.100 --> 00:03.400 align:start\n<i>Contoh</i>\n')
        self.assertEqual((tr.format,tr.cues[0].label,tr.cues[0].start),('vtt','abc',2100))
    def test_bad_blocks(self):
        for s in ['', '1\n00:00:04,000 --> 00:00:02,000\nBad','1\nhello',
                  'WEBVTT\n00:00.000 --> 00:01.000\nMissing blank',
                  '1\n00:00:00,000 --> 00:00:01,000\nx\n2\n00:00:01,000 --> 00:00:02,000\ny']:
            with self.subTest(s=s),self.assertRaises(SubtitleError):parse_subtitles(s)
    def test_out_of_order_overlap(self):
        tr=parse_subtitles('2\n00:00:02,000 --> 00:00:04,000\nx\n\n1\n00:00:00,000 --> 00:00:03,000\ny')
        self.assertEqual(tr.cues[0].start,0)
        self.assertEqual(tr.summary()['overlaps'],1)
        self.assertTrue(tr.warnings)
    def test_search_literal_and_markup_unicode(self):
        tr=Track((Cue(0,1000,'<i>Café</i> &amp; C++!'),Cue(1000,2000,'Caféteria'),Cue(2000,3000,'CAFÉ')),'srt')
        self.assertEqual(len(search(tr,['café'])),2)
        self.assertEqual(len(search(tr,['C++','café'],all_terms=True)),1)
        self.assertEqual(search(tr,['missing']),[])
    def test_search_matches_equivalent_unicode_without_changing_cue_text(self):
        text = '<i>CAFE\u0301</i> と ガラス'
        tr = Track((Cue(0, 1000, text),), 'srt')
        hits = search(tr, ['café', 'カ\u3099ラス'], all_terms=True)
        self.assertEqual([hit['text'] for hit in hits], [text])
    def test_search_keeps_accents_significant_at_word_boundaries(self):
        tr = Track((Cue(0, 1000, 'cafe\u0301'),), 'srt')
        self.assertEqual(search(tr, ['cafe']), [])
    def test_search_orders_greek_marks_before_casefold(self):
        # U+0345 folds to iota, which would prevent the grave accent reordering.
        tr = Track((Cue(0, 1000, 'α\u0345\u0300'),), 'srt')
        self.assertEqual(len(search(tr, ['\u1fb2'])), 1)
    def test_suggest_counts_equivalent_keywords_once(self):
        tr = Track((Cue(0, 60000, 'Café cafe\u0301'),), 'srt')
        candidate, = suggest(tr, ['café', 'cafe\u0301'])
        self.assertEqual(candidate.terms, ('café',))
        self.assertEqual(candidate.score, 15)
    def test_clip_intersection_and_rebase(self):
        tr=Track((Cue(1000,6000,'first'),Cue(6000,8000,'second'),Cue(8000,9000,'outside')),'srt')
        out=clip(tr,3000,8000)
        self.assertEqual([(c.start,c.end) for c in out.cues],[(0,3000),(3000,5000)])
        self.assertEqual(len(out.cues),2)
        self.assertEqual(parse_subtitles(render_srt(out)).cues[0].text,'first')
        self.assertEqual(tr.cues[0].start,1000)
    def test_empty_and_outside_range(self):
        tr=Track((Cue(0,1000,'first'),Cue(3000,4000,'second')),'srt')
        for a,b in [(1000,2000),(0,5000),(2000,2000),(-1,500)]:
            with self.assertRaises(SubtitleError): clip(tr,a,b)
    def test_suggest_nonoverlap_deterministic(self):
        tr=read_track(Path('examples/workshop.srt'))
        cs=suggest(tr,['hook','caption'],limit=5)
        self.assertTrue(cs)
        self.assertEqual(cs,suggest(tr,['hook','caption'],limit=5))
        for i,c in enumerate(cs):
            self.assertLessEqual(60000,c.end-c.start)
            self.assertLessEqual(c.end-c.start,120000)
            self.assertLessEqual(c.end,tr.duration)
            self.assertGreater(c.hit_cues,0)
            for d in cs[:i]: self.assertFalse(c.start<d.end and d.start<c.end)
        self.assertEqual(suggest(tr,['not here']),[])
    def test_candidate_limits(self):
        tr=Track((Cue(0,1000,'hook'),),'srt')
        self.assertEqual(suggest(tr,['hook']),[])
        for lo,hi in [(5,120),(60,121),(90,60)]:
            with self.assertRaises(SubtitleError):suggest(tr,['hook'],min_seconds=lo,max_seconds=hi)
    def test_vtt_srt_equivalence(self):
        a=read_track('examples/workshop.srt'); b=read_track('examples/workshop.vtt')
        self.assertEqual([(c.start,c.end,c.text) for c in a.cues],[(c.start,c.end,c.text) for c in b.cues])

if __name__=='__main__':unittest.main()
