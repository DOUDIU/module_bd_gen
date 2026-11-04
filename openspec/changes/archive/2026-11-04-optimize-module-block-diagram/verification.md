# 验收记录

日期：2026-11-04。环境：Windows，Python 3.14.5，Matplotlib 3.11.2。

## 自动化与规格对应

命令：`python -m unittest discover -s tests -v`。

| 规格要求 | 验收证据 |
| --- | --- |
| 常见端口声明 | parser 测试覆盖 ANSI/非 ANSI、多名称、跨行、行首逗号、方向/类型/符号位宽、wire logic、参数括号与非 ANSI 顺序 |
| 注释与布局标签 | parser 与 baseline 测试覆盖注释伪模块/端口、连续空行、同行标签、模块间状态隔离、非 ANSI 样式与顺序 |
| 模块选择和明确诊断 | parser 测试覆盖多模块选择、缺失模块、重复/缺失声明、接口宏、自定义类型、interface/modport、转义名、数组与缺失位宽边界；原 ANSI 头部示例通过 |
| 保持布局语义 | rendering 测试验证端口顺序、颜色和相邻分组变化；原示例目视核对 |
| 按实际内容调整画布 | rendering 包围盒检查 100 个长名称端口、80 字符以上模块名、空侧、不重叠、不裁切、模块名在框内、零端口 |
| 表达信号方向 | rendering 测试检查左右各 input/output/inout 共六种组合，并目视核对 directions 图 |
| 可复用且无导入副作用 | baseline 子进程检查 pyplot 未加载；rendering 检查 Figure 返回、禁用窗口、默认预览、SVG/PDF canvas |
| 明确输入来源 | CLI 子进程检查 UTF-8/BOM 文件、stdin、模块选择和 help；无参数示例预览与资源关闭通过 |
| 图片导出与窗口控制 | CLI 检查 PNG/SVG/PDF 文件签名、非空、无显示服务、覆盖不可用 GUI 后端、预览与导出并用、无输出目的拒绝 |
| 可操作错误信息 | CLI 检查读取/编码/语法/多模块/后缀/父目录错误、模拟 savefig/replace 失败、stderr/退出码、旧文件保留、临时文件清理 |

## 视觉核对

使用 `python tests/render_examples.py` 生成原示例、复杂接口、六种箭头组合和长名称接口；产物在被忽略的临时目录中。

- PNG：直接检查原示例、复杂接口、方向组合及 100 端口长名称图。
- PDF：使用现有 Poppler pdftoppm 栅格化，检查原示例、复杂接口、长名称图。
- SVG：使用 Edge 无窗口浏览器渲染，检查原示例、复杂接口与长名称图。大型原尺寸 SVG 需要浏览器滚动查看，文件画布与包围盒测试没有裁切。
- 核对结果：标签完整、颜色/分组正常、模块名在框内、箭头方向正确。长名称会增加画布尺寸，符合设计取舍。

## 独立审查与修正

独立只读审查发现五类 Important 问题，均先增加测试确认失败，再修正并验证通过：

1. 非 ANSI 位宽宏漏检及无关模块体宏误报 → `test_nonansi_width_macro_is_rejected`、`test_unrelated_body_macros_do_not_affect_ports`。
2. wire logic 合法组合被拒绝 → `test_wire_logic_net_type_is_supported`。
3. case 和结束作用域标签干扰后续端口 → `test_body_scopes_and_labels_do_not_hide_ports`。
4. SVG/PDF canvas 缺少 get_renderer → `test_vector_backends_can_build_and_export_figures`。
5. 位宽上下界缺失及嵌套冒号误判 → `test_missing_range_bounds_are_rejected`、`test_range_separator_respects_expressions`。

没有暂缓的 Minor 发现。审查未判断的范围逐项裁定：

- 完整表达式有效性与模块体语义：维持接口解析器边界，不扩展为编译器；代价是不能替代 HDL 编译验证。
- 接口提取之后的未结束注释、缺失 endmodule：保留模块头输入的宽容行为，不验证整个文件完整性；代价是框图成功不证明源码可编译。
- 包围整个模块的条件编译：不展开和判定模块是否会被编译，所选模块内的接口宏仍拒绝；代价是用户须选择实际需要的源码接口。
- 像素视觉质量与 SVG/PDF 查看器一致性：由主实施流程补充上述视觉核对，而非依赖审查推断。
- 生成的插件技能：不在功能代码审查范围内，保留初始化产物；代价是本次未审查第三方生成器的技能实现。

## 范围与检查

`module_snapshot.py` 无改动。依赖安装声明已运行验证，README 中库调用与文件、stdin、三格式导出示例已运行。`git diff --check` 与 `openspec validate optimize-module-block-diagram --strict` 均通过。

## 参数化位宽显示补充验收

用户确认将原“保留符号位宽”要求修改为“根据模块参数默认值显示数值”。已同步提案、解析与绘图规格、设计及任务；原示例的 K=128 兼容基线相应改为 `[127:0]`，名称、颜色、方向与分组保持原验收结果。

- 参数测试覆盖 W=16 → `[15:0]`、int/integer 默认值、同声明多参数、引用和括号、模块层 parameter/localparam、ANSI/非 ANSI、模块隔离、四种进制与下划线常量、常见整数运算及向零截断。
- 失败测试覆盖未知参数、循环、函数调用、除零、X/Z、复杂类型、条件定义和过大移位：保留完整原范围并提供 warning。安全表达式测试确保函数/属性调用不被执行。
- PNG 实际图形和 PDF（Poppler 渲染）目视确认 request_a/request_b/response_data 都显示 `[15:0]`；SVG 导出内容同样为 `[15:0]`，不含原 W 表达式；新增测试同时检查 Figure 标签与三种格式的导出。
- 独立审查发现类内参数可能泄漏到模块作用域；先复现失败，再跳过 class/endclass，并覆盖参数化类、同名类内参数及 typedef class 前向声明。修正后参数测试 11/11 通过。
- 审查未判断的 HDL 中间位宽/符号传播与实例/generate elaboration 继续按既定范围排除；代价是该工具仅计算常见整数位宽，不替代 HDL 编译器。原渲染和 CLI 不在增量审查范围，由完整回归继续覆盖。无暂缓 Minor 问题。
- 本轮完整命令：`python -m unittest discover -s tests -v`，46 项全部通过；OpenSpec 严格校验及 `git diff --check` 通过。原工作区中其他用户改动保持不变。
