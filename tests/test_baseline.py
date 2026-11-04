"""原示例兼容性及导入边界。"""
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]


class BaselineTests(unittest.TestCase):
    def test_original_example(self):
        import module_bd_gen as tool
        signals, name = tool.parse_verilog(tool.verilog_code)
        self.assertEqual(name, 'paillier_top')
        self.assertEqual([s['name'] for s in signals], [
            'clk', 'rst_n', 'task_cmd', 'task_req', 'task_end', 'enc_m_data',
            'enc_m_valid', 'homo_add_c1', 'homo_add_c1_valid', 'homo_add_c2',
            'homo_add_c2_valid', 'final_result'])
        self.assertEqual([s['group_id'] for s in signals], [0, 0, 1, 1, 1, 2, 2, 3, 3, 3, 3, 4])
        self.assertEqual(signals[2]['size'], '[1:0]')
        self.assertEqual(signals[5], dict(type='input', size='[127:0]',
                         name='enc_m_data', position='right', color='#008800', group_id=2))
        self.assertEqual(signals[-1], dict(type='output', size='[127:0]',
                         name='final_result', position='left', color='#D32F2F', group_id=4))

    def test_import_has_no_plotting_side_effect(self):
        result = subprocess.run([sys.executable, '-c',
            "import sys; sys.argv=['tool','--invalid']; import module_bd_gen; "
            "assert 'matplotlib.pyplot' not in sys.modules"],
            cwd=ROOT, capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == '__main__':
    unittest.main()
