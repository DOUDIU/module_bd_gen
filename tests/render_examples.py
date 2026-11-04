"""手动视觉验收：python tests/render_examples.py，产物进入忽略目录。"""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from module_bd_gen import draw_block_diagram, parse_verilog, verilog_code


def main():
    output = ROOT / '.test-artifacts'
    output.mkdir(exist_ok=True)
    cases = {'example': verilog_code,
             'interface': (ROOT/'examples/interface.v').read_text(encoding='utf-8'),
             'directions': 'module directions(input li, output lo, inout lb,\n'
                           '// <right>\ninput ri, output ro, inout rb);',
             'long': 'module '+ 'module_'+'M'*80 +'(\n' +
                     ',\n'.join('input port_'+'x'*80+str(i) for i in range(100)) + '\n);'}
    for name, code in cases.items():
        fig = draw_block_diagram(*parse_verilog(code), show=False)
        for fmt in ('png','svg','pdf'):
            fig.savefig(output/f'{name}.{fmt}')
        plt.close(fig)
    print(output)


if __name__ == '__main__':
    main()
