import io
from pathlib import Path
import unittest
import warnings

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

from module_bd_gen import parse_verilog, draw_block_diagram


class ParameterTests(unittest.TestCase):
    def test_default_width_is_numeric(self):
        ports, _ = parse_verilog('module m#(parameter W=16)(input [W-1:0] data);')
        self.assertEqual(ports[0]['size'], '[15:0]')

    def test_typed_defaults_references_and_multiple_names(self):
        code = '''module m#(parameter integer W=16, N=(W*2),
parameter int BASE=4)(input [N-1:BASE/2] a, b);'''
        ports, _ = parse_verilog(code)
        self.assertEqual([p['size'] for p in ports], ['[31:2]', '[31:2]'])

    def test_body_parameters_and_localparams_are_module_scoped(self):
        code = '''module other#(parameter W=8)(input [W-1:0] x); endmodule
module target(a); parameter W=16; localparam N=W+4;
function f; parameter W=3; f=W; endfunction
input [N-1:0] a; endmodule'''
        ports, _ = parse_verilog(code, module_name='target')
        self.assertEqual(ports[0]['size'], '[19:0]')

    def test_body_default_can_resolve_ansi_port(self):
        ports, _ = parse_verilog('module m(input [W-1:0] a); parameter W=16; endmodule')
        self.assertEqual(ports[0]['size'], '[15:0]')

    def test_class_local_parameters_do_not_leak_into_module(self):
        code = '''module m#(parameter W=16)(input [W-1:0] a);
class C; parameter W=3; endclass
endmodule'''
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter('always')
            ports, _ = parse_verilog(code)
        self.assertEqual(ports[0]['size'], '[15:0]')
        self.assertEqual(caught, [])
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter('always')
            ports, _ = parse_verilog('module m(input [W-1:0] a); class C#(parameter W=3); endclass endmodule')
        self.assertEqual(ports[0]['size'], '[W-1:0]')
        self.assertTrue(caught)

    def test_forward_class_declaration_does_not_hide_parameters(self):
        ports, _ = parse_verilog('module m(input [W-1:0] a); typedef class C; parameter W=16; endmodule')
        self.assertEqual(ports[0]['size'], '[15:0]')

    def test_common_integer_operations_and_literals(self):
        cases = [('16', '[15:0]'), ('1_6', '[15:0]'), ("8'h10", '[15:0]'), ("6'b010000", '[15:0]'),
                 ("8'd16", '[15:0]'), ("8'o20", '[15:0]'),
                 ('(4 << 2)', '[15:0]'), ('(20 & 31) | 3', '[22:0]'),
                 ('7/2', '[2:0]'), ('-7/2', '[-4:0]'),
                 ('-7%2', '[-2:0]'), ('(~0)^3', '[-5:0]')]
        for expr, expected in cases:
            with self.subTest(expr=expr):
                ports, _ = parse_verilog(f'module m#(parameter W={expr})(input [W-1:0] a);')
                self.assertEqual(ports[0]['size'], expected)

    def test_unresolved_preserves_entire_range_and_warns(self):
        for defaults, size in [('W=16', '[W-1:UNKNOWN]'), ('W=BAD', '[W-1:0]'),
                               ('W=N,N=W', '[W-1:0]'), ('W=f(16)', '[W-1:0]'),
                               ('W=1/0', '[W-1:0]'), ("W=8'hxx", '[W-1:0]'),
                               ('logic [3:0] W=16', '[W-1:0]'),
                               ('W=1 << 100000000', '[W-1:0]')]:
            with self.subTest(defaults=defaults), warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter('always')
                ports, _ = parse_verilog(f'module m#(parameter {defaults})(input {size} data);')
                self.assertEqual(ports[0]['size'], size)
                self.assertTrue(caught)
                message = str(caught[-1].message)
                self.assertIn('data', message)
                self.assertIn(size, message)
                self.assertIn('line', message)

    def test_conditional_parameter_is_not_assumed_active(self):
        code = '''module m(input [W-1:0] a);
`ifdef OPTION
parameter W=16;
`endif
endmodule'''
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter('always')
            ports, _ = parse_verilog(code)
        self.assertEqual(ports[0]['size'], '[W-1:0]')
        self.assertTrue(caught)

    def test_input_expressions_never_execute_python(self):
        with warnings.catch_warnings(record=True):
            warnings.simplefilter('always')
            ports, _ = parse_verilog('''module m#(
parameter W=__import__("os").getcwd()
)(input [W-1:0] data);''')
        self.assertEqual(ports[0]['size'], '[W-1:0]')

    def test_preview_and_exports_use_resolved_label(self):
        ports, name = parse_verilog((Path(__file__).resolve().parents[1]/'examples/interface.v').read_text(encoding='utf-8'))
        fig = draw_block_diagram(ports, name, show=False)
        try:
            labels = [t.get_text() for t in fig.axes[0].texts if t.get_gid() == 'port-label']
            self.assertIn('request_a [15:0]', labels)
            for fmt, signature in [('png', b'\x89PNG'), ('svg', b'<?xml'), ('pdf', b'%PDF')]:
                output = io.BytesIO()
                fig.savefig(output, format=fmt)
                self.assertTrue(output.getvalue().startswith(signature))
                if fmt == 'svg':
                    self.assertIn(b'request_a [15:0]', output.getvalue())
        finally:
            plt.close(fig)


if __name__ == '__main__':
    unittest.main()
