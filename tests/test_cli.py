import contextlib
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.figure import Figure

import module_bd_gen as tool

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT/'module_bd_gen.py'


class CliTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root/'input.v'
        self.source.write_text('module m(input a, output b); endmodule', encoding='utf-8-sig')

    def tearDown(self):
        plt.close('all')

    def run_cli(self, *args, input=None, env=None):
        environment = os.environ.copy()
        environment.pop('DISPLAY', None)
        environment['MPLBACKEND'] = 'Agg'
        if env:
            environment.update(env)
        return subprocess.run([sys.executable, str(SCRIPT), *map(str, args)],
            input=input, capture_output=True, text=True, encoding='utf-8',
            errors='replace', env=environment, timeout=40)

    def test_help_does_not_load_plotting(self):
        result = self.run_cli('--help', env={'MPLBACKEND': 'invalid_backend'})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('--no-show', result.stdout)
        self.assertIn('--module', result.stdout)

    def test_file_bom_and_stdin_export_same_labels(self):
        file_out, stdin_out = self.root/'file.svg', self.root/'stdin.svg'
        result = self.run_cli(self.source, '--module','m','--output',file_out,'--no-show')
        self.assertEqual(result.returncode, 0, result.stderr)
        result = self.run_cli('-', '--module','m','--output',stdin_out,'--no-show',
                              input='module m(input a, output b); endmodule')
        self.assertEqual(result.returncode, 0, result.stderr)
        for path in (file_out, stdin_out):
            text = path.read_text(encoding='utf-8')
            self.assertIn('<!-- a -->', text)
            self.assertIn('<!-- b -->', text)
            self.assertIn('<!-- m -->', text)

    def test_exports_all_formats_and_closes_figures(self):
        signatures = {'.png': b'\x89PNG', '.svg': b'<?xml', '.pdf': b'%PDF'}
        for suffix, signature in signatures.items():
            with self.subTest(suffix=suffix):
                output = self.root/('output'+suffix)
                with patch.object(plt, 'show', side_effect=AssertionError('unexpected window')):
                    self.assertEqual(tool.main([str(self.source),'--output',str(output),'--no-show']), 0)
                self.assertTrue(output.read_bytes().startswith(signature))
                self.assertGreater(output.stat().st_size, 100)
                self.assertEqual(plt.get_fignums(), [])
        self.assertEqual(sorted(p.name for p in self.root.iterdir()),
                         ['input.v','output.pdf','output.png','output.svg'])

    def test_headless_overrides_unusable_gui_backend(self):
        output = self.root/'headless.png'
        result = self.run_cli(self.source,'--output',output,'--no-show', env={'MPLBACKEND':'TkAgg'})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(output.exists())

    def test_default_example_and_preview_cleanup(self):
        with patch.object(plt, 'show') as show:
            self.assertEqual(tool.main([]), 0)
        show.assert_called_once_with()
        self.assertEqual(plt.get_fignums(), [])

    def test_can_preview_and_export(self):
        output = self.root/'preview.png'
        with patch.object(plt, 'show') as show:
            self.assertEqual(tool.main([str(self.source),'--output',str(output)]), 0)
        show.assert_called_once_with()
        self.assertTrue(output.exists())
        self.assertEqual(plt.get_fignums(), [])

    def test_no_show_requires_output(self):
        result = self.run_cli('--no-show')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('--output', result.stderr)

    def test_input_failures_do_not_overwrite(self):
        output = self.root/'existing.png'
        cases = [('missing.v', None), ('invalid.v', 'not a module'),
                 ('unsupported.v', 'module m(input custom_t a);'),
                 ('multi.v', 'module a(); endmodule module b(); endmodule')]
        for name, code in cases:
            with self.subTest(name=name):
                source = self.root/name
                if code is not None:
                    source.write_text(code, encoding='utf-8')
                output.write_bytes(b'original')
                result = self.run_cli(source, '--output',output,'--no-show')
                self.assertNotEqual(result.returncode, 0)
                self.assertTrue(result.stderr)
                self.assertNotIn('Traceback', result.stderr)
                self.assertEqual(output.read_bytes(), b'original')

    def test_invalid_encoding_and_bad_output_targets(self):
        invalid = self.root/'encoding.v'
        invalid.write_bytes(b'\xff\xfe\x80')
        for source, output in [(invalid,self.root/'bad.png'),
                               (self.source,self.root/'bad.gif'),
                               (self.source,self.root/'missing'/'out.png')]:
            with self.subTest(output=output):
                result = self.run_cli(source,'--output',output,'--no-show')
                self.assertNotEqual(result.returncode, 0)
                self.assertTrue(result.stderr)
                self.assertNotIn('Traceback', result.stderr)
                self.assertFalse(output.exists())

    def test_failed_save_and_replace_preserve_old_output(self):
        for target in ['matplotlib.figure.Figure.savefig', 'os.replace']:
            with self.subTest(target=target):
                output = self.root/'old.png'
                output.write_bytes(b'original')
                with patch(target, side_effect=OSError('simulated write failure')), \
                     contextlib.redirect_stderr(io.StringIO()) as error:
                    status = tool.main([str(self.source),'--output',str(output),'--no-show'])
                self.assertNotEqual(status, 0)
                self.assertIn('simulated write failure', error.getvalue())
                self.assertEqual(output.read_bytes(), b'original')
                self.assertEqual(sorted(p.name for p in self.root.iterdir()), ['input.v','old.png'])
                self.assertEqual(plt.get_fignums(), [])


if __name__ == '__main__':
    unittest.main()
