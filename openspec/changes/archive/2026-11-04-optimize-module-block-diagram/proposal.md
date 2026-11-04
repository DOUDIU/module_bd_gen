# Proposal

## Why

当前脚本依赖内嵌示例和逐行正则，只支持部分端口声明，导入时直接绘图；实际 Verilog 接口容易漏解析，长名称布局和自动导出也缺少保障。将其完善为可复用、可验证的模块框图工具，同时保留现有注释标签和空行分组习惯。

## What Changes

- 支持常见 ANSI 与非 ANSI 端口声明、input/output/inout、wire/reg/logic、signed/unsigned、跨行声明及同一声明多个端口。
- 正确忽略行注释和块注释中的伪端口，仅在行注释中识别现有布局标签；根据所选模块参数默认值计算可解析的位宽，无法计算时保留原表达式并提示。
- 增加文件和标准输入入口、多模块显式选择、PNG/SVG/PDF 导出与无窗口模式；无参数执行仍展示内嵌示例。
- 根据实际文本尺寸调整布局，明确双向端口箭头，保留位置、颜色、声明顺序和空行分组。
- 分离解析、布局、绘图与命令行，导入不产生绘图副作用；补充测试、依赖说明和使用示例。

## Capabilities

### New Capabilities

- `verilog-interface-parsing`: 将明确支持的 Verilog/SystemVerilog 模块端口解析为有序、带布局信息的数据，诊断不支持的语法。
- `block-diagram-rendering`: 生成可复用图形，适配文本与分组，表达端口方向。
- `diagram-cli`: 通过示例、文件或标准输入生成预览和导出图片，并提供明确错误信息。

### Modified Capabilities

无，项目尚无主规格。

## Impact

- 主要涉及 `module_bd_gen.py`、`README.md`，新增测试、端口样例及依赖声明；不修改 `module_snapshot.py`。
- 沿用 Python、Matplotlib，解析不引入第三方 HDL 编译器；测试优先使用标准库 unittest。
- 保留 `parse_verilog(code)` 的 `(signals, module_name)` 返回约定及既有信号字段，保留 `draw_block_diagram(signals, module_name)` 的默认预览行为。
- **BREAKING**：含多个模块而未指定目标、缺失模块或不支持的接口语法将明确报错，替代静默混合端口、遗漏端口或使用 UnknownModule。
- 不含 GUI 编辑器、HDL 宏预处理、完整语义分析、实例参数覆盖或性能提升指标；参数求值限有界整数常量表达式，本次优化以正确性和可用性为验收重点。
