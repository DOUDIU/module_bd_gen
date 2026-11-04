import re
import argparse
import ast
import os
from pathlib import Path
import sys
import tempfile
import warnings
from bisect import bisect_right
from dataclasses import dataclass

# --- Constants for Visual Spacing ---
INTRA_GROUP_SPACING = 0.2  # 组内信号的垂直间距 (较小)
INTER_GROUP_SPACING = 0.5  # 组与组之间的垂直间距 (较大)

class VerilogParseError(ValueError):
    """接口无法可靠解析，消息包含原始行号。"""


class WidthResolutionWarning(UserWarning):
    """位宽无法可靠求值，已保留原始表达式。"""


@dataclass(frozen=True)
class _Token:
    value: str
    offset: int
    line: int


_IDENTIFIER = re.compile(r'[a-zA-Z_][a-zA-Z0-9_$]*\Z')
_LEXEME = re.compile(r'"(?:\\.|[^"\\])*"|\\\S+|[a-zA-Z_][a-zA-Z0-9_$]*|\d[\d_]*|<<|>>|[^\s]')
_COMMENT_OR_STRING = re.compile(r'"(?:\\.|[^"\\])*"|//[^\n]*|/\*[\s\S]*?\*/')
_DIRECTIONS = {'input', 'output', 'inout'}
_QUALIFIERS = {'wire', 'reg', 'logic', 'signed', 'unsigned'}


def _fail(message, token=None):
    raise VerilogParseError(f'line {token.line if token else 1}: {message}')


def _scan(code):
    """以空格覆盖注释，保留行号及单行标签，不解释字符串中的注释。"""
    starts = [0] + [m.end() for m in re.finditer('\n', code)]
    comments = {}

    def mask(match):
        value = match.group()
        if value.startswith('"'):
            return value
        if value.startswith('//'):
            comments[bisect_right(starts, match.start())] = value[2:]
        return ''.join('\n' if c == '\n' else ' ' for c in value)

    cleaned = _COMMENT_OR_STRING.sub(mask, code)
    tokens = [_Token(m.group(), m.start(), bisect_right(starts, m.start()))
              for m in _LEXEME.finditer(cleaned)]
    return tokens, comments


def _balanced_end(tokens, start):
    pairs = {'(': ')', '[': ']', '{': '}'}
    stack = []
    for i in range(start, len(tokens)):
        value = tokens[i].value
        if value in pairs:
            stack.append(pairs[value])
        elif value in pairs.values():
            if not stack or stack.pop() != value:
                _fail('括号不匹配', tokens[i])
            if not stack:
                return i
    _fail('括号未闭合', tokens[start])


def _split_declarations(tokens):
    """仅在括号外的逗号处拆分。"""
    result, start, i = [], 0, 0
    while i < len(tokens):
        if tokens[i].value in ('(', '[', '{'):
            i = _balanced_end(tokens, i) + 1
            continue
        if tokens[i].value == ',':
            if i == start:
                _fail('空端口声明', tokens[i])
            result.append(tokens[start:i])
            start = i + 1
        i += 1
    if start < len(tokens):
        result.append(tokens[start:])
    elif tokens:
        _fail('末尾逗号之后缺少端口', tokens[-1])
    return result


def _parse_declarations(tokens):
    direction, size = None, ''
    ports = []
    for chunk in _split_declarations(tokens):
        macro = next((t for t in chunk if t.value == '`'), None)
        if macro:
            _fail('不支持端口声明中的宏预处理', macro)
        i = 0
        if chunk[0].value in _DIRECTIONS:
            direction, size, i = chunk[0].value, '', 1
            qualifiers = []
            while i < len(chunk) and chunk[i].value in _QUALIFIERS:
                qualifiers.append(chunk[i].value)
                i += 1
            if (('reg' in qualifiers and ('wire' in qualifiers or 'logic' in qualifiers)) or
                    len(set(qualifiers) & {'signed', 'unsigned'}) > 1 or
                    len(qualifiers) != len(set(qualifiers))):
                _fail('冲突或重复的端口限定词', chunk[0])
            if i < len(chunk) and chunk[i].value == '[':
                end = _balanced_end(chunk, i)
                values = [t.value for t in chunk[i+1:end]]
                if not _has_range_bounds(values):
                    _fail('位宽必须包含范围上下界', chunk[i])
                size = ''.join(t.value for t in chunk[i:end+1])
                i = end + 1
        if direction is None or len(chunk) != i + 1 or not _IDENTIFIER.fullmatch(chunk[i].value):
            _fail('不支持的端口语法（支持普通名称、wire/reg/logic、单 packed 范围）', chunk[0])
        token = chunk[i]
        if token.value in _DIRECTIONS | _QUALIFIERS:
            _fail('缺少有效端口名', token)
        ports.append((dict(type=direction, size=size, name=token.value), token))
    return ports


def _range_separator(values):
    """定位顶层范围分隔符，跳过括号、条件表达式及包作用域符。"""
    depth, ternary, separators = 0, 0, []
    for i, value in enumerate(values):
        if value in {'(', '[', '{'}:
            depth += 1
        elif value in {')', ']', '}'}:
            depth -= 1
        elif depth == 0:
            if value == '?':
                ternary += 1
            elif value == ':':
                if ((i > 0 and values[i-1] == ':') or
                        (i+1 < len(values) and values[i+1] == ':')):
                    continue
                if ternary:
                    ternary -= 1
                else:
                    separators.append(i)
    if len(separators) == 1 and 0 < separators[0] < len(values)-1 and ternary == 0:
        return separators[0]
    return None


def _has_range_bounds(values):
    return _range_separator(values) is not None


def _modules(tokens):
    modules, active = [], None
    for i, token in enumerate(tokens):
        if token.value == 'module':
            if active is not None:
                _fail('前一模块缺少 endmodule', token)
            if i + 1 == len(tokens) or not _IDENTIFIER.fullmatch(tokens[i+1].value):
                _fail('不支持的模块名', token)
            active = (tokens[i+1].value, i, None)
        elif token.value == 'endmodule' and active is not None:
            modules.append((active[0], active[1], i))
            active = None
    if active is not None:
        modules.append((active[0], active[1], len(tokens)))
    return modules


def _body_declarations(body):
    """遍历模块层端口/参数声明，保留条件上下文并跳过嵌套作用域。"""
    opens = {'function': 'endfunction', 'task': 'endtask', 'generate': 'endgenerate',
             'begin': 'end', 'fork': 'join', 'case': 'endcase',
             'casex': 'endcase', 'casez': 'endcase', 'class': 'endclass'}
    stack, conditions = [], []
    i = 0
    while i < len(body):
        token = body[i]
        value = token.value
        if value == '`':
            directive = body[i+1].value if i+1 < len(body) else ''
            if directive in {'ifdef', 'ifndef'}:
                conditions.append(token)
            elif directive == 'endif' and conditions:
                conditions.pop()
            # 模块体无关指令不参与接口解析；声明内部的宏在声明解析时拒绝。
            line = token.line
            while i < len(body) and body[i].line == line:
                i += 1
            continue
        if value == 'class' and i > 0 and body[i-1].value == 'typedef':
            # 前向类声明没有 endclass，不得吞掉之后的模块层声明。
            while i < len(body) and body[i].value != ';':
                i += 1
        elif value in opens:
            stack.append(opens[value])
        elif stack:
            if value == stack[-1] or (stack[-1] == 'join' and value in {'join_any', 'join_none'}):
                stack.pop()
        elif value in _DIRECTIONS | {'parameter', 'localparam'}:
            start = i
            while i < len(body) and body[i].value != ';':
                i += 1
            if i == len(body):
                _fail('声明缺少分号', token)
            yield body[start:i], bool(conditions)
        i += 1


def _body_ports(body):
    declarations = []
    for declaration, conditional in _body_declarations(body):
        if declaration[0].value in _DIRECTIONS:
            if conditional:
                _fail('不支持端口声明中的条件宏预处理', declaration[0])
            declarations.extend(_parse_declarations(declaration))
    return declarations


_INTEGER_TOKEN = re.compile(
    r"(?:\d[\d_]*\s*)?'\s*[sS]?\s*[bBoOdDhH]\s*[0-9a-fA-F_xXzZ?]+"
    r'|\d[\d_]*|[a-zA-Z_][a-zA-Z0-9_$]*|<<|>>|[()+\-*/%&|^~]')
_BASED_INTEGER = re.compile(r"(?:(\d[\d_]*))?'([sS]?)([bBoOdDhH])([0-9a-fA-F_]+)\Z")
_MAX_INTEGER_BITS = 4096


def _checked_integer(value):
    if type(value) is not int or value.bit_length() > _MAX_INTEGER_BITS:
        raise ValueError('整数超出求值范围')
    return value


def _integer_literal(text):
    text = re.sub(r'\s|_', '', text)
    if "'" not in text:
        return _checked_integer(int(text, 10))
    match = _BASED_INTEGER.fullmatch(text)
    if not match:
        raise ValueError('不支持含 X/Z 的整数常量')
    width, signed, base, digits = match.groups()
    value = int(digits, {'b': 2, 'o': 8, 'd': 10, 'h': 16}[base.lower()])
    bits = int(width) if width else max(32, value.bit_length())
    if not 0 < bits <= _MAX_INTEGER_BITS:
        raise ValueError('整数常量位数超出范围')
    value &= (1 << bits) - 1
    if signed and value & (1 << (bits-1)):
        value -= 1 << bits
    return _checked_integer(value)


def _evaluate_integer(expression, resolve):
    """只解释白名单 AST 节点；绝不执行源码或接受属性/函数调用。"""
    if len(expression) > 4096:
        raise ValueError('表达式过长')
    normalized, names, end = [], {}, 0
    for match in _INTEGER_TOKEN.finditer(expression):
        if expression[end:match.start()].strip():
            raise ValueError('不支持的表达式语法')
        value = match.group()
        if _IDENTIFIER.fullmatch(value):
            alias = f'_p{len(names)}'
            names[alias] = value
            normalized.append(alias)
        elif value[0].isdigit() or value.startswith("'"):
            normalized.append(str(_integer_literal(value)))
        else:
            normalized.append(value)
        end = match.end()
    if expression[end:].strip():
        raise ValueError('不支持的表达式语法')
    tree = ast.parse(' '.join(normalized), mode='eval')
    if sum(1 for _ in ast.walk(tree)) > 128:
        raise ValueError('表达式过于复杂')

    def visit(node, depth=0):
        if depth > 32:
            raise ValueError('表达式嵌套过深')
        if isinstance(node, ast.Constant) and type(node.value) is int:
            return _checked_integer(node.value)
        if isinstance(node, ast.Name):
            return resolve(names[node.id])
        if isinstance(node, ast.UnaryOp):
            value = visit(node.operand, depth+1)
            if isinstance(node.op, ast.UAdd):
                return value
            if isinstance(node.op, ast.USub):
                return _checked_integer(-value)
            if isinstance(node.op, ast.Invert):
                return _checked_integer(~value)
        if isinstance(node, ast.BinOp):
            left, right = visit(node.left, depth+1), visit(node.right, depth+1)
            op = node.op
            if isinstance(op, ast.Add):
                value = left + right
            elif isinstance(op, ast.Sub):
                value = left - right
            elif isinstance(op, ast.Mult):
                value = left * right
            elif isinstance(op, (ast.Div, ast.Mod)):
                if right == 0:
                    raise ValueError('除数为零')
                quotient = (abs(left) // abs(right)) * (-1 if (left < 0) != (right < 0) else 1)
                value = quotient if isinstance(op, ast.Div) else left - quotient*right
            elif isinstance(op, (ast.LShift, ast.RShift)):
                if not 0 <= right <= _MAX_INTEGER_BITS:
                    raise ValueError('移位位数超出求值范围')
                value = left << right if isinstance(op, ast.LShift) else left >> right
            elif isinstance(op, ast.BitAnd):
                value = left & right
            elif isinstance(op, ast.BitOr):
                value = left | right
            elif isinstance(op, ast.BitXor):
                value = left ^ right
            else:
                raise ValueError('不支持的运算符')
            return _checked_integer(value)
        raise ValueError('不支持的表达式（仅支持整数和基本运算）')

    return visit(tree.body)


def _parameter_defaults(header, body):
    defaults = {}

    def collect(tokens, conditional=False):
        supported, bits, unsigned = True, None, False
        for chunk in _split_declarations(tokens):
            equal = next((i for i, t in enumerate(chunk) if t.value == '='), None)
            if equal is None or equal == 0:
                continue
            name = chunk[equal-1].value
            if not _IDENTIFIER.fullmatch(name):
                continue
            prefix = [t.value for t in chunk[:equal-1]]
            if prefix:
                supported = all(v in {'parameter', 'localparam', 'int', 'integer', 'signed', 'unsigned'} for v in prefix)
                bits = 32 if 'int' in prefix or 'integer' in prefix else None
                unsigned = 'unsigned' in prefix
            expression = ' '.join(t.value for t in chunk[equal+1:])
            definition = (expression, bits, unsigned) if supported and not conditional else None
            defaults[name] = None if name in defaults else definition

    collect(header)
    for declaration, conditional in _body_declarations(body):
        if declaration[0].value in {'parameter', 'localparam'}:
            collect(declaration, conditional)
    return defaults


def _resolve_widths(ports, defaults):
    cache, visiting = {}, set()

    def resolve(name):
        if name in cache:
            return cache[name]
        if name not in defaults:
            raise ValueError(f'未知参数 {name}')
        if defaults[name] is None:
            raise ValueError(f'参数 {name} 的类型、条件定义或重复定义无法确定')
        if name in visiting or len(visiting) >= 32:
            raise ValueError(f'参数 {name} 存在循环引用或依赖过深')
        visiting.add(name)
        try:
            expression, bits, unsigned = defaults[name]
            value = _evaluate_integer(expression, resolve)
            if bits is not None and not (0 if unsigned else -(1 << (bits-1))) <= value < (1 << (bits if unsigned else bits-1)):
                raise ValueError(f'参数 {name} 超出声明类型范围')
            cache[name] = value
            return value
        finally:
            visiting.remove(name)

    for signal, token in ports:
        original = signal['size']
        if not original:
            continue
        values = [t.value for t in _scan(original[1:-1])[0]]
        separator = _range_separator(values)
        try:
            upper = _evaluate_integer(' '.join(values[:separator]), resolve)
            lower = _evaluate_integer(' '.join(values[separator+1:]), resolve)
            signal['size'] = f'[{upper}:{lower}]'
        except (ValueError, SyntaxError, RecursionError) as error:
            warnings.warn(f"line {token.line}: 端口 {signal['name']} 位宽 {original} 保留原表达式：{error}",
                          WidthResolutionWarning, stacklevel=3)


def _apply_layout(ports, code, comments, module_line):
    position, color, group = 'left', '#000000', 0
    previous_line = None
    lines = code.splitlines()
    cursor = module_line
    # 声明位置决定样式；非 ANSI 的最终顺序稍后由模块头恢复。
    for signal, token in sorted(ports, key=lambda pair: pair[1].offset):
        if previous_line is not None and any(not line.strip() for line in lines[previous_line:token.line-1]):
            group += 1
        for line in range(cursor, token.line + 1):
            comment = comments.get(line, '')
            if '<right>' in comment:
                position = 'right'
            if '<left>' in comment:
                position = 'left'
            match = re.search(r'<color=(#[0-9a-fA-F]{6})>', comment)
            if match:
                color = match[1]
        signal.update(position=position, color=color, group_id=group)
        cursor, previous_line = token.line + 1, token.line


def parse_verilog(verilog_code, module_name=None):
    """解析受支持的模块接口；失败抛出带行号的 VerilogParseError。

    返回 (signals, module_name)。多模块源码必须显式指定 module_name。
    使用模块参数默认值计算常见整数位宽；不进行宏展开或完整 HDL 语义分析。
    """
    tokens, comments = _scan(verilog_code)
    modules = _modules(tokens)
    if not modules:
        _fail('未找到 module 声明')
    names = [m[0] for m in modules]
    if len(set(names)) != len(names):
        _fail('重复模块名: ' + ', '.join(names))
    if module_name is None:
        if len(modules) != 1:
            _fail('多个模块，请指定 --module: ' + ', '.join(names))
        module_name = names[0]
    if module_name not in names:
        _fail(f'未找到模块 {module_name}；可选: ' + ', '.join(names))
    _, start, end = modules[names.index(module_name)]
    selected = tokens[start:end]
    i = 2
    parameter_header = []
    if i < len(selected) and selected[i].value == '#':
        i += 1
        if i >= len(selected) or selected[i].value != '(':
            _fail('参数表缺少左括号', selected[0])
        parameter_end = _balanced_end(selected, i)
        parameter_header = selected[i+1:parameter_end]
        i = parameter_end + 1
    if i < len(selected) and selected[i].value == '(':
        close = _balanced_end(selected, i)
        head = selected[i+1:close]
        i = close + 1
    else:
        head = []
    if i >= len(selected) or selected[i].value != ';':
        _fail('模块接口后缺少分号', selected[min(i, len(selected)-1)])
    if any(t.value == '`' for t in selected[:i]):
        _fail('不支持接口宏预处理', next(t for t in selected[:i] if t.value == '`'))
    body = selected[i+1:]
    ansi = not head or head[0].value in _DIRECTIONS
    if ansi:
        ports = _parse_declarations(head)
    else:
        header_names = []
        for chunk in _split_declarations(head):
            if len(chunk) != 1 or not _IDENTIFIER.fullmatch(chunk[0].value):
                _fail('不支持的非 ANSI 端口表', chunk[0])
            if chunk[0].value in header_names:
                _fail('重复端口: ' + chunk[0].value, chunk[0])
            header_names.append(chunk[0].value)
        ports = _body_ports(body)
        found = [s['name'] for s, _ in ports]
        if set(found) != set(header_names):
            _fail('模块头与端口声明不匹配，缺失或额外端口: ' +
                  ', '.join(sorted(set(found) ^ set(header_names))), selected[0])
        # 保持字典关联，布局元数据按声明位置计算。
        ports.sort(key=lambda pair: header_names.index(pair[0]['name']))
    seen = set()
    for signal, token in ports:
        if signal['name'] in seen:
            _fail('重复端口: ' + signal['name'], token)
        seen.add(signal['name'])
    _apply_layout(ports, verilog_code, comments, selected[0].line)
    _resolve_widths(ports, _parameter_defaults(parameter_header, body))
    return [signal for signal, _ in ports], module_name

def _calculate_side_height(signals):
    """按相邻分组切换计算高度，兼容非 ANSI 端口重排。"""
    if not signals:
        return 0
    return INTRA_GROUP_SPACING + sum(
        INTER_GROUP_SPACING if a['group_id'] != b['group_id'] else INTRA_GROUP_SPACING
        for a, b in zip(signals, signals[1:]))


def _layout_diagram(signals, texts, module_text, title, renderer, dpi):
    """使用点作为数据单位；留足导出后端字体度量差异的空间。"""
    def measure(text):
        box = text.get_window_extent(renderer)
        return box.width * 72 / dpi, box.height * 72 / dpi

    sizes = [measure(text) for text in texts]
    module_w, module_h = measure(module_text)
    title_w, title_h = measure(title)
    row = max(18, INTRA_GROUP_SPACING * 72, max((h for _, h in sizes), default=0) + 10)
    group_row = max(row + 10, INTER_GROUP_SPACING * 72)
    sides = {side: [i for i, s in enumerate(signals) if s['position'] == side]
             for side in ('left', 'right')}
    offsets = {}
    for indices in sides.values():
        offset = 0
        for n, i in enumerate(indices):
            if n:
                previous = signals[indices[n-1]]
                offset += group_row if previous['group_id'] != signals[i]['group_id'] else row
            offsets[i] = offset
    pad, margin, link, gap = 24, 24, 36, 8
    box_w = max(200, module_w + 2*pad)
    box_h = max(80, module_h + 2*pad, max(offsets.values(), default=0) + row + 2*pad)
    left_w = max((sizes[i][0] for i in sides['left']), default=0) + link + gap
    right_w = max((sizes[i][0] for i in sides['right']), default=0) + link + gap
    width = max(left_w + box_w + right_w + 2*margin, title_w + 2*margin)
    spare = (width - left_w - box_w - right_w - 2*margin) / 2
    box_left, box_bottom = margin + spare + left_w, margin
    box_top = box_bottom + box_h
    height = box_top + 24 + title_h + margin
    positions = [(box_left - link - gap if s['position'] == 'left' else box_left + box_w + link + gap,
                  box_top - pad - row/2 - offsets[i]) for i, s in enumerate(signals)]
    return width, height, (box_left, box_bottom, box_w, box_h), positions


def draw_block_diagram(signals, module_name, *, show=True):
    """绘制并返回 Figure；show=False 适用于保存或嵌入，调用者负责关闭。"""
    import matplotlib.pyplot as plt
    import matplotlib.patches as patches

    fig = plt.figure(figsize=(2, 2), dpi=100)
    original_canvas = fig.canvas
    try:
        if not hasattr(fig.canvas, 'get_renderer'):
            # SVG/PDF canvas 没有文本测量 API，使用相同字体的 Agg 度量。
            from matplotlib.backends.backend_agg import FigureCanvasAgg
            FigureCanvasAgg(fig)
        ax = fig.add_axes((0, 0, 1, 1))
        ax.axis('off')
        common = dict(va='center', parse_math=False, usetex=False, fontfamily='DejaVu Sans')
        texts = [ax.text(0, 0, f"{s['name']} {s['size']}".rstrip(), fontsize=10,
                         ha='right' if s['position'] == 'left' else 'left',
                         color=s['color'], gid='port-label', **common) for s in signals]
        module_text = ax.text(0, 0, module_name, fontsize=16, fontweight='bold',
                              ha='center', color='#1A237E', gid='module-name', **common)
        title = ax.text(0, 0, f"Block Diagram for '{module_name}'", fontsize=18,
                        ha='center', gid='diagram-title', **common)
        fig.canvas.draw()
        width, height, box, positions = _layout_diagram(
            signals, texts, module_text, title, fig.canvas.get_renderer(), fig.dpi)
        fig.set_size_inches(width/72, height/72)
        ax.set_xlim(0, width)
        ax.set_ylim(0, height)
        left, bottom, box_w, box_h = box
        right = left + box_w
        rect = patches.Rectangle((left, bottom), box_w, box_h, linewidth=1.5,
                                  edgecolor='black', facecolor='lightblue', alpha=0.7)
        ax.add_patch(rect)
        module_text.set_position((left+box_w/2, bottom+box_h/2))
        title.set_position((width/2, height-32))
        for s, text, (x, y) in zip(signals, texts, positions):
            text.set_position((x, y))
            is_left = s['position'] == 'left'
            inside = (left if is_left else right, y)
            outside = (x+8 if is_left else x-8, y)
            start, end = (inside, outside) if s['type'] == 'output' else (outside, inside)
            style = '<|-|>' if s['type'] == 'inout' else '-|>'
            ax.add_patch(patches.FancyArrowPatch(start, end, arrowstyle=style,
                         mutation_scale=9, lw=1.2, color=s['color'],
                         shrinkA=0, shrinkB=0, gid='port-arrow'))
        fig.canvas.draw()
        fig.set_canvas(original_canvas)
        if show:
            plt.show()
        return fig
    except Exception:
        plt.close(fig)
        raise

# --- 主程序 ---
# 示例Verilog代码，增加了一个被注释掉的信号以供测试
verilog_code = """
module paillier_top#(
    parameter K = 128
)( 
    // This is the first group
    input                 clk,
    input                 rst_n,

    input       [1 :0]    task_cmd,
    // output reg [7:0]   commented_out_port,  // This line will now be ignored
    input                 task_req,
    output reg            task_end,

    // This is the second group, separated by a blank line
    // <right> <color=#008800>
    input       [K-1:0]   enc_m_data,
    input                 enc_m_valid,

    // This is the third group
    // <color=#ff00ff>
    input       [K-1:0]   homo_add_c1,
    input                 homo_add_c1_valid,
    input       [K-1:0]   homo_add_c2,
    input                 homo_add_c2_valid,

    // <left> <color=#D32F2F>
    output reg [K-1:0]   final_result
);
"""

def main(argv=None):
    """文件/标准输入/示例入口，处理预期错误并管理图形生命周期。"""
    parser = argparse.ArgumentParser(
        description='从 Verilog 模块接口生成框图；支持常见 ANSI/非 ANSI，非完整 HDL 编译器。')
    parser.add_argument('input', nargs='?', help='UTF-8 Verilog 文件，- 为标准输入；省略使用内嵌示例')
    parser.add_argument('--module', help='目标模块名，多模块输入必须指定')
    parser.add_argument('--output', type=Path, help='输出 PNG/SVG/PDF，按后缀选择格式')
    parser.add_argument('--no-show', action='store_true', help='仅导出，不显示窗口（无显示环境可用）')
    args = parser.parse_args(argv)
    if args.no_show and args.output is None:
        parser.error('--no-show 必须同时指定 --output')
    fig = None
    try:
        if args.output:
            if args.output.suffix.lower() not in {'.png', '.svg', '.pdf'}:
                raise ValueError(f'不支持的输出后缀: {args.output}；请使用 PNG/SVG/PDF')
            if not args.output.parent.is_dir():
                raise ValueError(f'输出父目录不存在: {args.output.parent}')
        if args.input == '-':
            code = sys.stdin.read().lstrip('\ufeff')
        elif args.input:
            code = Path(args.input).read_text(encoding='utf-8-sig')
        else:
            code = verilog_code
        signals, module_name = parse_verilog(code, module_name=args.module)
        if args.no_show:
            import matplotlib
            matplotlib.use('Agg')
        import matplotlib.pyplot as plt
        fig = draw_block_diagram(signals, module_name, show=False)
        if args.output:
            _save_figure(fig, args.output)
        if not args.no_show:
            plt.show()
        return 0
    except (OSError, UnicodeError, ValueError) as error:
        print(f'错误: {error}', file=sys.stderr)
        return 1
    finally:
        if fig is not None:
            import matplotlib.pyplot as plt
            plt.close(fig)


def _save_figure(fig, output):
    """在目标目录完成临时保存后替换，避免失败破坏已有图片。"""
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=output.parent, prefix='.module-bd-',
                                         suffix=output.suffix.lower(), delete=False) as stream:
            temporary = Path(stream.name)
        fig.savefig(temporary, format=output.suffix[1:].lower())
        os.replace(temporary, output)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


if __name__ == '__main__':
    raise SystemExit(main())
