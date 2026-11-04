# verilog-interface-parsing Specification

## Purpose

从用户提供的 Verilog 或常见 SystemVerilog 模块接口中提取完整、有序的端口与显示属性，为框图生成提供可靠输入；同时明确语法边界，对无法可靠理解的接口给出诊断，避免输出缺失端口的误导性图形。

## Requirements

### Requirement: 支持常见端口声明
系统 SHALL 支持 ANSI 和非 ANSI 声明、input/output/inout、可选 wire/reg/logic 与 signed/unsigned、单个 packed 范围、同声明多个名称及跨行声明；按参数求值规则处理位宽，端口顺序与模块头一致。

#### Scenario: ANSI 多名称与跨行声明
- **WHEN** 输入包含跨行的 `input logic signed [W-1:0] a, b,` 和 `output logic done`
- **THEN** 得到 a、b、done 三个端口，a 和 b 共享声明方向与符号位宽，名称不被类型词替代

### Requirement: 参数化位宽数值显示
系统 SHALL 使用所选模块头及模块层 parameter/localparam 默认值计算位宽上下界，支持整数、参数引用、括号和常见整数算术。上下界均可求值时 SHALL 在解析结果、预览及导出中显示十进制数值；未知引用、循环依赖、不支持语法及无效运算 SHALL 保留完整原范围并给出含端口名和原因的提示。求值不得执行输入代码。

#### Scenario: 参数默认值转换为数值
- **WHEN** 模块包含 `parameter W=16` 和端口范围 `[W-1:0]`
- **THEN** 端口 size 与图片标签为 `[15:0]`，无须用户修改源码

#### Scenario: 参数引用与模块隔离
- **WHEN** 所选模块定义 W=16、N=W*2，另一模块定义 W=8
- **THEN** 所选模块的 `[N-1:0]` 显示为 `[31:0]`，另一模块的参数不影响结果

#### Scenario: 无法可靠求值
- **WHEN** 范围依赖未知参数、不支持的函数、循环默认值或除零运算
- **THEN** 保留完整原范围并提示原因，其他可求值端口正常生成

#### Scenario: 非 ANSI 声明顺序
- **WHEN** 模块头为 `module m(a,b);`，模块体按 b、a 顺序声明 output b 和 input a
- **THEN** 返回 a、b 顺序及各自正确的方向

### Requirement: 注释与布局标签
系统 SHALL 排除行注释和块注释中的模块与端口；仅将行注释中的 `<left>`、`<right>`、`<color=#RRGGBB>` 用作布局指令，默认左侧黑色，状态持续至下一个指令。有效端口之间的源码空行 SHALL 产生分组间隔。

#### Scenario: 排除被注释接口
- **WHEN** 输入包含块注释中的伪模块、注释掉的端口和有效端口前的布局标签
- **THEN** 只解析真实模块及端口，标签影响其所在位置之后的端口，块注释内容不改变标签状态

#### Scenario: 分组与兼容返回
- **WHEN** 解析现有内嵌示例，或使用行首逗号和空行分组的接口
- **THEN** 保留 `(signals, module_name)` 返回结构和 type、size、name、position、color、group_id 字段，初始组不被多余拆分，连续空行只产生一次组切换

### Requirement: 模块选择和明确诊断
系统 SHALL 隔离模块边界；单模块可自动选择，多模块必须指定名称。缺失模块、找不到指定模块、重复端口、缺失端口声明及所选接口中的不支持语法 SHALL 报错并说明原因，不返回静默截断的结果。

#### Scenario: 多模块输入
- **WHEN** 源码包含两个模块且没有指定名称
- **THEN** 报错并列出可选模块；指定其中一个后只返回该模块端口

#### Scenario: 超出语法边界
- **WHEN** 所选接口包含宏条件、interface/modport、自定义端口类型、转义标识符、多维 packed 范围或 unpacked 端口数组
- **THEN** 报告不支持的接口语法及可定位的源码行，不生成不完整框图

#### Scenario: 只提供模块接口
- **WHEN** 输入为完整闭合的 module 参数与端口头且未包含 endmodule
- **THEN** 允许解析 ANSI 端口头，兼容现有示例输入
