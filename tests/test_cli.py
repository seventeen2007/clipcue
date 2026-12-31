import subprocess,sys,tempfile,unittest,json
from pathlib import Path

class CLITests(unittest.TestCase):
    def cmd(self,*args):
        return subprocess.run([sys.executable,'-m','clipcue',*map(str,args)],text=True,capture_output=True)
    def test_inspect_json(self):
        p=self.cmd('inspect','examples/workshop.vtt','--json')
        self.assertEqual(p.returncode,0,p.stderr)
        self.assertEqual(json.loads(p.stdout)['cues'],22)
    def test_search_json(self):
        p=self.cmd('search','examples/workshop.srt','-k','hook','--json')
        self.assertEqual(p.returncode,0,p.stderr)
        self.assertEqual(len(json.loads(p.stdout)),4)
    def test_suggest_export_roundtrip_and_no_overwrite(self):
        p=self.cmd('suggest','examples/workshop.srt','-k','hook','--json')
        self.assertEqual(p.returncode,0,p.stderr)
        c=json.loads(p.stdout)[0]
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/'clip.srt'
            args=['export','examples/workshop.srt','--start',c['start'],'--end',c['end'],'-o',out]
            self.assertEqual(self.cmd(*args).returncode,0)
            original=out.read_bytes()
            self.assertEqual(self.cmd(*args).returncode,2)
            self.assertEqual(out.read_bytes(),original)
            p=self.cmd('inspect',out,'--json')
            self.assertEqual(p.returncode,0,p.stderr)
            self.assertGreater(json.loads(p.stdout)['cues'],3)
    def test_reject_source_overwrite_and_invalid_range(self):
        source=Path('examples/workshop.srt')
        before=source.read_bytes()
        p=self.cmd('export',source,'--start','00:00:00,000','--end','00:01:00,000','-o',source)
        self.assertEqual(p.returncode,2)
        self.assertEqual(before,source.read_bytes())
        self.assertEqual(self.cmd('suggest',source,'-k','hook','--min','1').returncode,2)
    def test_plain_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            source=Path(tmp)/'source.vtt';out=Path(tmp)/'clean.srt'
            source.write_text('WEBVTT\n\n0\n00:00.000 --> 00:02.000\n<b>Hello</b> &amp; world')
            p=self.cmd('export',source,'--start','00:00.000','--end','00:02.000','--plain','-o',out)
            self.assertEqual(p.returncode,0,p.stderr)
            self.assertIn('Hello & world',out.read_text())
    def test_missing_file(self):
        self.assertEqual(self.cmd('inspect','does-not-exist.srt').returncode,2)

if __name__=='__main__':unittest.main()
