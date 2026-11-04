import unittest
import warnings
from module_bd_gen import parse_verilog


class ParserTests(unittest.TestCase):
    def setUp(self):
        # 未知符号/不支持的表达式保留行为在这些测试中是预期的；提示由参数测试验证。
        context = warnings.catch_warnings(record=True)
        context.__enter__()
        self.addCleanup(context.__exit__, None, None, None)

    def test_comments_and_nested_parameters(self):
        code = '''/* module fake(input bad); */
module real #(parameter W = f(2, (3+4))) (
  input [W-1:0] good // output wrong
);'''
        ports, name = parse_verilog(code)
        self.assertEqual(name, 'real')
        self.assertEqual([(p['name'], p['size']) for p in ports], [('good', '[W-1:0]')])

    def test_module_selection(self):
        code = 'module a(input x); endmodule module b(output y); endmodule'
        with self.assertRaisesRegex(ValueError, 'a.*b'):
            parse_verilog(code)
        ports, name = parse_verilog(code, module_name='b')
        self.assertEqual((name, [p['name'] for p in ports]), ('b', ['y']))
        with self.assertRaisesRegex(ValueError, 'missing'):
            parse_verilog(code, module_name='missing')

    def test_missing_and_malformed_module(self):
        for code in ['', '// module fake(input a);', 'module m(input a;', 'module m#(parameter W=2)(input a); module b(input b);']:
            with self.subTest(code=code), self.assertRaises(ValueError):
                parse_verilog(code)

    def test_ansi_multiple_names_multiline_and_types(self):
        ports, _ = parse_verilog('''module m(
input logic signed [W-1:0] a,
 b
, output reg unsigned [7:0] c, d
, inout wire e
, input f);''')
        self.assertEqual([(p['name'], p['type'], p['size']) for p in ports], [
            ('a','input','[W-1:0]'), ('b','input','[W-1:0]'),
            ('c','output','[7:0]'), ('d','output','[7:0]'),
            ('e','inout',''), ('f','input','')])

    def test_non_ansi_order_and_body_isolation(self):
        ports, _ = parse_verilog('''module m(a,b,c);
output reg [3:0] b,c;
input a;
wire internal_var;
function f(input ignored); f=ignored; endfunction
endmodule''')
        self.assertEqual([(p['name'],p['type'],p['size']) for p in ports], [
            ('a','input',''), ('b','output','[3:0]'), ('c','output','[3:0]')])

    def test_non_ansi_missing_or_duplicate_ports(self):
        for code in ['module m(a,b); input a; endmodule',
                     'module m(a,a); input a; endmodule',
                     'module m(a); input a; output a; endmodule',
                     'module m(a); input a,z; endmodule']:
            with self.subTest(code=code), self.assertRaises(ValueError):
                parse_verilog(code)

    def test_tags_blank_groups_and_same_line_tags(self):
        ports, _ = parse_verilog('''module m(

input a,
// a comment does not separate groups
input b,


/* <left> <color=#ffffff> input fake; */
input c, // <right> <color=#123456>
input d,

input e);''')
        self.assertEqual([p['group_id'] for p in ports], [0,0,1,1,2])
        self.assertEqual([p['position'] for p in ports], ['left','left','right','right','right'])
        self.assertEqual([p['color'] for p in ports], ['#000000','#000000','#123456','#123456','#123456'])

    def test_tags_are_module_local_and_follow_nonansi_declarations(self):
        code = '''module first(input x); // <right>
endmodule
module second(a,b,c);
input b; // <right>

output a;
input c; // <left>
endmodule'''
        ports, _ = parse_verilog(code, module_name='second')
        self.assertEqual([p['name'] for p in ports], ['a','b','c'])
        self.assertEqual([p['position'] for p in ports], ['right','right','left'])
        self.assertEqual([p['group_id'] for p in ports], [1,0,1])

    def test_unsupported_interfaces_report_line(self):
        for decl in ['input custom_t a', 'bus.master p', 'input \\escaped ',
                     'input [1:0][2:0] a', 'input a[2:0]',
                     '`ifdef X\ninput a\n`endif', 'input a, input a']:
            with self.subTest(decl=decl), self.assertRaisesRegex(ValueError, r'line \d+'):
                parse_verilog('module m(\n'+decl+'\n);')

    def test_nonansi_macro_condition_is_not_silently_ignored(self):
        with self.assertRaisesRegex(ValueError, r'line \d+'):
            parse_verilog('module m(a);\n`ifdef X\ninput a;\n`endif\nendmodule')

    def test_empty_module(self):
        self.assertEqual(parse_verilog('module empty(); endmodule'), ([], 'empty'))

    def test_nonansi_width_macro_is_rejected(self):
        with self.assertRaisesRegex(ValueError, r'line \d+'):
            parse_verilog('module m(a); input [`W-1:0] a; endmodule')

    def test_unrelated_body_macros_do_not_affect_ports(self):
        code = '''module m(a); input a;
`ifdef X
wire x;
`endif
function f(input x); f=x; endfunction
endmodule'''
        ports, _ = parse_verilog(code)
        self.assertEqual([p['name'] for p in ports], ['a'])

    def test_wire_logic_net_type_is_supported(self):
        ports, _ = parse_verilog('module m(input wire logic signed [3:0] a); endmodule')
        self.assertEqual([(p['name'],p['type'],p['size']) for p in ports], [('a','input','[3:0]')])

    def test_body_scopes_and_labels_do_not_hide_ports(self):
        code = '''module m(a,b,c); input a;
initial case (1) 1: ; endcase
output b;
function f(input ignored); begin : calculation f=ignored; end endfunction : f
inout c;
endmodule'''
        ports, _ = parse_verilog(code)
        self.assertEqual([(p['name'],p['type']) for p in ports], [('a','input'),('b','output'),('c','inout')])

    def test_missing_range_bounds_are_rejected(self):
        for width in ['[:]', '[3:]', '[:0]', '[(A?3:0)]', '[3:0:1]']:
            with self.subTest(width=width), self.assertRaisesRegex(ValueError, r'line \d+'):
                parse_verilog(f'module m(input {width} a);')

    def test_range_separator_respects_expressions(self):
        for width in ['[(A?3:0):0]', '[A?3:0:0]', '[pkg::W-1:0]']:
            with self.subTest(width=width):
                ports, _ = parse_verilog(f'module m(input {width} a);')
                self.assertEqual(ports[0]['size'], width)


if __name__ == '__main__':
    unittest.main()
