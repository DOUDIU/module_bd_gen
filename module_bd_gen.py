import re
import matplotlib.pyplot as plt
import matplotlib.patches as patches

# --- Constants for Visual Spacing ---
INTRA_GROUP_SPACING = 0.2  # 组内信号的垂直间距 (较小)
INTER_GROUP_SPACING = 0.5  # 组与组之间的垂直间距 (较大)

def parse_verilog(verilog_code):
    """
    解析Verilog代码，提取模块名和带分组信息的信号。
    此版本修复了以下BUG：
    1. 正确处理空行分组，第一组信号不再分离。
    2. 忽略被注释掉的信号定义。
    """
    signal_pattern = re.compile(r"\s*(input|output)\s+(?:reg|wire)?\s*(\[[^\]]+\])?\s*(\w+)")
    
    signals = []
    module_name = "UnknownModule"
    current_position = 'left'
    current_color = '#000000'
    
    # --- 修正后的分组逻辑 ---
    group_id = 0
    group_break_pending = False

    module_match = re.search(r"module\s+(\w+)", verilog_code)
    if module_match:
        module_name = module_match.group(1)

    for line in verilog_code.splitlines():
        # 规则 1: 空行标记一个潜在的组分隔
        if not line.strip():
            if signals:  # 确保在已有信号后才响应空行
                group_break_pending = True
            continue

        # 规则 2: 将行分割为代码区和注释区
        code_part = line.split('//', 1)[0]
        comment_part = ""
        if '//' in line:
            comment_part = line.split('//', 1)[1]

        # 仅在注释区解析标签
        if '<right>' in comment_part: current_position = 'right'
        if '<left>' in comment_part: current_position = 'left'
        color_match = re.search(r'<color=(#[0-9a-fA-F]{6})>', comment_part)
        if color_match: current_color = color_match.group(1)

        # 仅在代码区解析信号
        match = signal_pattern.search(code_part)
        if match:
            # 如果之前有空行分隔，则此信号开启一个新组
            if group_break_pending:
                group_id += 1
                group_break_pending = False  # 重置标志

            signal_type, size, name = match.groups()
            size_text = size.replace(" ", "") if size else ""
            
            signal_info = {
                'type': signal_type, 'size': size_text, 'name': name,
                'position': current_position, 'color': current_color,
                'group_id': group_id  # 添加正确的组ID
            }
            signals.append(signal_info)
            
    return signals, module_name

def _calculate_side_height(signals):
    """辅助函数：计算一侧信号布局所需的总高度"""
    if not signals:
        return 0
    
    num_groups = 0
    if signals:
        num_groups = len(set(s['group_id'] for s in signals))
        
    height = (len(signals) * INTRA_GROUP_SPACING + 
              (num_groups - 1) * (INTER_GROUP_SPACING - INTRA_GROUP_SPACING))
    return height

def draw_block_diagram(signals, module_name):
    """
    根据解析出的信号信息绘制模块框图 (此函数无需修改)。
    """
    left_signals = [s for s in signals if s['position'] == 'left']
    right_signals = [s for s in signals if s['position'] == 'right']

    # --- 布局计算 ---
    left_height = _calculate_side_height(left_signals)
    right_height = _calculate_side_height(right_signals)
    content_height = max(left_height, right_height, 1)
    
    box_width = 4
    box_height = content_height + INTRA_GROUP_SPACING * 2

    fig_height = box_height + 2
    fig_width = 12
    fig, ax = plt.subplots(figsize=(fig_width, fig_height))

    # --- 绘制中心模块框 ---
    box_center_x = fig_width / 2
    box_center_y = fig_height / 2
    box_left, box_right = box_center_x - box_width/2, box_center_x + box_width/2
    box_bottom, box_top = box_center_y - box_height/2, box_center_y + box_height/2

    rect = patches.Rectangle((box_left, box_bottom), box_width, box_height,
                             linewidth=1.5, edgecolor='black', facecolor='lightblue', alpha=0.7)
    ax.add_patch(rect)
    ax.text(box_center_x, box_center_y, module_name, fontsize=16, 
            ha='center', va='center', fontweight='bold', color='#1A237E')

    # --- 绘制信号、连接线和箭头 ---
    def draw_signals_on_side(side_signals, start_x, text_align):
        if not side_signals:
            return
        
        y_pos = box_top - INTRA_GROUP_SPACING * 1.5
        is_left_side = text_align == 'right'
        
        for i, signal in enumerate(side_signals):
            if i > 0:
                prev_signal = side_signals[i-1]
                if signal['group_id'] != prev_signal['group_id']:
                    y_pos -= INTER_GROUP_SPACING
                else:
                    y_pos -= INTRA_GROUP_SPACING

            label = f"{signal['name']} {signal['size']}"
            ax.text(start_x, y_pos, label, color=signal['color'], fontsize=10, ha=text_align, va='center')
            
            line_start_x = start_x + 0.1 if is_left_side else box_right
            line_end_x = box_left if is_left_side else start_x - 0.1
            ax.plot([line_start_x, line_end_x], [y_pos, y_pos], color=signal['color'], lw=1.2)

            if (signal['type'] == 'input' and is_left_side) or (signal['type'] == 'output' and not is_left_side):
                plt.plot(line_end_x, y_pos, '>', color=signal['color'], markersize=5)
            else:
                plt.plot(line_start_x, y_pos, '<', color=signal['color'], markersize=5)

    draw_signals_on_side(left_signals, box_left - 0.5, 'right')
    draw_signals_on_side(right_signals, box_right + 0.5, 'left')
    
    # --- 格式化图表 ---
    ax.set_xlim(0, fig_width)
    ax.set_ylim(0, fig_height)
    ax.axis('off')
    plt.title(f"Block Diagram for '{module_name}'", fontsize=18, pad=20)
    plt.tight_layout()
    plt.show()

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

# 1. 解析Verilog代码
signals, module_name = parse_verilog(verilog_code)

# 2. 绘制框图
draw_block_diagram(signals, module_name)