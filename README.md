# Module Block Design Generator Script

### Introduction:

这是个根据Verilog模块的接口代码生成电路框图的python脚本。

### Tips:

该仓库有两个版本的脚本，
其中module_snapshot.py 是基于 [网友开源的仓库](https://gitee.com/qyley/module_snapshot.git)修改而得到，
其中module_bd_gen.py 是ChatGPT与Gemini2.5 PRO联手生成的脚本代码；当然，还结合了本人的部分拼接、整合。

个人更喜欢后者，后续会加入代码生成框以便于输入不同的代码。

## 安装与默认示例

已验证 Python 3.14.5 和 Matplotlib 3.11.2。建议使用虚拟环境：

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python module_bd_gen.py
```

无参数运行展示内嵌的 `paillier_top` 示例。桌面预览需要可用的图形后端；导入模块不会打开窗口。

## 接口解析范围

| 语法 | 支持情况 | 测试 |
| --- | --- | --- |
| ANSI、非 ANSI 端口；模块头声明顺序 | 支持 | `test_non_ansi_order_and_body_isolation` |
| input / output / inout | 支持 | `test_ansi_multiple_names_multiline_and_types` |
| wire / reg / logic、signed / unsigned | 支持常见组合（含 wire logic）；冲突限定词报错 | 同上及 `test_wire_logic_net_type_is_supported` |
| `[7:0]`、`[W-1:0]` | 支持单 packed 范围，根据模块参数默认值求值；W=16 时显示 `[15:0]` | `test_default_width_is_numeric` |
| 跨行、同声明多名称、行首逗号 | 支持 | 同上 |
| 行注释、块注释 | 忽略其中的伪模块与伪端口 | `test_comments_and_nested_parameters` |
| 参数表嵌套括号 | 支持定位与常见整数默认值求值；不执行源码 | `test_typed_defaults_references_and_multiple_names` |
| 只有完整 ANSI 模块头，没有 endmodule | 支持，保留原示例习惯 | `test_original_example` |
| 多模块源码 | 必须显式选择模块 | `test_module_selection` |
| 宏预处理、interface/modport、自定义端口类型 | 接口涉及这些语法时报错 | `test_unsupported_interfaces_report_line` |
| 转义标识符、多维 packed、unpacked 端口数组 | 不支持，报错并提供行号 | 同上 |

这是受限接口解析器，不是 HDL 编译器；模块体行为逻辑不会做语义检查。普通标识符允许字母或下划线起始，后续可含数字和 `$`。

参数化位宽默认显示计算后的数值。例如 `parameter W=16` 和 `input [W-1:0] data` 会得到 `data [15:0]`。支持所选模块头及模块层 `parameter` / `localparam`、同声明多个参数、参数引用、括号、十进制及常见二/八/十/十六进制整数常量，以及 `+ - * / % << >> & | ^ ~`；整数除法向零截断。未知参数、循环依赖、不支持的函数/类型、含 X/Z 的值或无效运算会保留完整原范围，并发出包含行号、端口名和原因的 `WidthResolutionWarning`（CLI 中输出到 stderr，不影响其他端口生成）。

求值采用有界整数运算（最长 4096 字符、128 个 AST 节点、32 层依赖/表达式嵌套、4096 位整数），不使用 Python eval。不展开宏，不处理实例参数覆盖、复杂类型、向量类型参数或完整 HDL 的表达式位宽/符号传播；普通 int/integer 参数超出声明范围时保留原表达式。没有参数定义的接口片段也可绘制，但无法确定的范围会保留并提示。

布局标签仅在 `//` 注释中生效：`<left>`、`<right>`、`<color=#RRGGBB>`。默认左侧黑色，空行只分组，不重置样式；同一行标签先于该行端口生效。连续空行只产生一次组切换。非 ANSI 端口的样式绑定声明位置，显示顺序仍按模块头。

### 兼容性变化

`parse_verilog(code)` 仍返回 `(signals, module_name)`，保留原信号字典字段。可选 `module_name` 参数用于选择模块。缺失模块、重名端口、声明缺失或超出支持范围的接口现在抛出 `VerilogParseError`（ValueError 子类），不再使用 UnknownModule 或返回遗漏、混合的端口。遇到这些错误请修正接口输入或显式选择模块。

## 在 Python 中复用

```python
from pathlib import Path
import matplotlib
matplotlib.use('Agg')  # 无窗口；需要交互预览时省略此行
import matplotlib.pyplot as plt
from module_bd_gen import parse_verilog, draw_block_diagram

code = Path('examples/interface.v').read_text(encoding='utf-8-sig')
signals, name = parse_verilog(code, module_name='interface_example')
fig = draw_block_diagram(signals, name, show=False)
fig.savefig('interface.png')
plt.close(fig)
```

`draw_block_diagram(signals, name)` 默认预览，返回 Figure；使用 `show=False` 只创建图形，由调用者保存并关闭。画布按文本和端口数量扩展，完整保留长名称；大量端口会生成较高图片。input 朝模块内、output 朝外、inout 为双向箭头，与所在侧无关。

## 命令行

```powershell
# 读取文件并预览
python module_bd_gen.py examples/interface.v

# 选择模块并导出，无需图形桌面
python module_bd_gen.py examples/interface.v --module interface_example --output interface.png --no-show
python module_bd_gen.py examples/interface.v --output interface.svg --no-show
python module_bd_gen.py examples/interface.v --output interface.pdf --no-show

# PowerShell 管道输入（建议 PowerShell 7，确保管道使用 UTF-8）
Get-Content -Raw -Encoding UTF8 examples/interface.v | python module_bd_gen.py - --output stdin.svg --no-show

# 导出内嵌示例，或导出后同时预览
python module_bd_gen.py --output example.png --no-show
python module_bd_gen.py examples/interface.v --output preview.png
python module_bd_gen.py --help
```

仅支持 `.png`、`.svg`、`.pdf` 后缀（大小写均可），输出父目录必须已存在。`--no-show` 必须搭配 `--output`。文件使用 UTF-8，接受 BOM；标准输入使用当前 Python 文本流编码。多模块文件通过 `--module` 选择，未指定会列出可选模块。

导出先写同目录临时文件，再原子替换目标。输入、解析或保存失败不会覆盖已有图片；错误写到 stderr 并返回 1，用法错误返回 2，成功返回 0。命令行会关闭自己创建的图形。

## 验证

```powershell
python -m unittest discover -s tests -v
python tests/render_examples.py
```

视觉验收脚本生成示例、复杂接口、六种箭头组合和 100 个长名称端口的 PNG/SVG/PDF，放入被 Git 忽略的 `.test-artifacts/`。
