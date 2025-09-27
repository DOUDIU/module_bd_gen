#coding=utf-8
'''
author : QyLey
modified:
- 绘图区域在输入框右边
- 组配置 // <left/right> <color=#RRGGBB>
- 信号位宽显示在名字旁边 name[7:0]
- 信号线带箭头，线宽统一
- 保存功能：Save PS
- 每组信号默认颜色黑色，方向左边
- 组配置遇到空行后失效
'''
import re
from tkinter import *
from tkinter import filedialog

help_info = '''// put your verilog module declaration here
// group config line example:
// <left> <color=#ff0000>
// <right> <color=#0000ff>
module paillier_top#(
        parameter K             = 128
    ,   parameter N             = 32
)(
        input                   clk
    ,   input                   rst_n   

    ,   input       [1  :0]     task_cmd
    ,   input                   task_req
    ,   output  reg             task_end

    // <right> <color=#00ff00>
    ,   input       [K-1:0]     enc_m_data
    ,   input                   enc_m_valid
    ,   input       [K-1:0]     enc_r_data
    ,   input                   enc_r_valid

    ,   input       [K-1:0]     dec_c_data
    ,   input                   dec_c_valid
    
    // <right> <color=#ff00ff>
    ,   input       [K-1:0]     homo_add_c1
    ,   input                   homo_add_c1_valid
    ,   input       [K-1:0]     homo_add_c2
    ,   input                   homo_add_c2_valid

    ,   input       [K-1:0]     scalar_mul_c1
    ,   input                   scalar_mul_c1_valid
    ,   input       [K-1:0]     scalar_mul_const
    ,   input                   scalar_mul_const_valid

    ,   output  reg [K-1:0]     enc_out_data
    ,   output  reg             enc_out_valid
);
'''

class painter(object):
    def find_len(self, content):
        h = 1
        l = [10]
        for v in content:
            h += 1
            lv = 1 if v[0] == '_' else len(v)+2
            for m in content[v]:
                h += 1
                l.append(lv+len(m)+1)
        return h, max(l)

    def __init__(self):
        # 主窗口，左边文本框，右边画布
        self.root = Tk()
        self.root.geometry('1920x1080')
        self.root.title("module_snapshot")

        # 输入框
        self.txt = Text(self.root, bg='white')
        self.txt.insert(END,help_info)
        self.txt.place(rely=0.0, relx=0.0, relheight=0.9, relwidth=0.30)

        # 绘图区
        self.cv = Canvas(self.root, bg="white")
        self.cv.place(rely=0.0, relx=0.3, relheight=0.9, relwidth=0.70)

        # 按钮
        self.btn = Button(self.root, text='Generate', command=self.run)
        self.btn.place(relx=0.20, rely=0.92, relwidth=0.15, relheight=0.06)

        self.root.mainloop()

    def read_line(self, s, cur_side, cur_color):
        ln = s.strip()
        if ln.startswith(','):
            ln = ln[1:].strip()

        # 空行 -> 结束当前配置，恢复默认
        if ln == "":
            return ["reset", [], "", 'left', "#000000"]

        # 组配置行： // <left> <color=...>
        if ln.startswith('//'):
            cfg = re.findall(r"<(.*?)>", ln)
            for c in cfg:
                if c.lower() == 'left':
                    cur_side = 'left'
                elif c.lower() == 'right':
                    cur_side = 'right'
                elif c.lower().startswith('color='):
                    cur_color = c.split('=')[1]
            return ["config", [], "", cur_side, cur_color]

        if ln.startswith('module'):
            parts = re.split(r"[\s#(]", ln[6:].strip(), 1)
            return ["module", [], parts[0], cur_side, cur_color]
        if ln.startswith('<a'):
            match = re.search(r'<a\s*>(.*?)</a>', ln)
            if match:
                return ["abbr", [], match.group(1).strip(), cur_side, cur_color]
            return [None, [], "", cur_side, cur_color]

        port_pattern = re.compile(
            r"^\s*"
            r"(input|output|inout)\s+"
            r"(?:reg|wire|logic)?\s*"
            r"(\[.*?\])?\s*"
            r"(\w+)"
        )
        match = port_pattern.match(ln)

        if not match:
            return [None, [], "", cur_side, cur_color]

        sig_io = match.group(1)
        width_str = match.group(2) if match.group(2) else ''
        sig_name = match.group(3)

        sig = [sig_name, sig_io, width_str, cur_color]
        return ["signal", sig, "", cur_side, cur_color]

    def run(self):
        self.cv.delete("all")
        module_declaration = self.txt.get(0.0,END)
        md_lines = re.split(r"[\n]",module_declaration)
        
        i = 0
        t_last = None
        self.name = ""
        self.abbr = ""
        self.left = {}
        self.right = {}
        cur_side = 'left'
        cur_color = "#000000"

        for ln in md_lines:
            [t, sig, mname, cur_side, cur_color] = self.read_line(ln, cur_side, cur_color)
            if t == 'reset':   # 空行 -> 恢复默认
                cur_side = 'left'
                cur_color = "#000000"
            elif t == 'module':
                self.name = mname
            elif t == 'abbr':
                self.abbr = mname
            elif t == 'signal':
                if t_last != 'signal':
                    i = i+1
                kk = "_"+str(i)
                if cur_side == 'right':
                    if kk not in self.right:
                        self.right[kk] = {}
                    self.right[kk][sig[0]] = [sig[1],sig[2],sig[3]]
                else:
                    if kk not in self.left:
                        self.left[kk] = {}
                    self.left[kk][sig[0]] = [sig[1],sig[2],sig[3]]
            t_last = t
            
        self.hl, self.ll = self.find_len(self.left)
        self.hr, self.lr = self.find_len(self.right)
        self.draw()
        return
        
    def draw(self):
        border_x = 100
        border_y = 100
        line_x = 13
        line_y = 28
        ctr_maxwidth = 10
        line_width = 2  # 统一线宽
        
        sss = re.split(r"[_]",self.name)
        title = sss[0]
        i = len(sss[0])
        
        for s in sss[1:]:
            if i < ctr_maxwidth and len(s)<ctr_maxwidth/2:
                title = title + '_' + s
                i = i+len(s)+1
            else:
                title = title + '\n_' + s
                i = len(s)+1
        if self.abbr:
            title = title + '\n(' + self.abbr + ')'
        title_ln = re.split(r"[\n]",title)
        ln_num = len(title_ln)-1
        
        line_mid = max(len(t) for t in title_ln)
        height = line_y*max(self.hl, self.hr)
        width = line_x*(2*max(self.ll,self.lr)+line_mid+2)
        
        self.cv.create_rectangle(border_x,border_y,width+border_x,height+border_y, fill = 'white', width = 2)
        
        start_y = (height+border_y*2-ln_num*line_y)/2
        for idx,s in enumerate(title_ln):
            self.cv.create_text(border_x+width/2,start_y + idx*line_y,
                                text=s,fill ='#808080',anchor = "c",font=('Courier', 15, 'bold'))
        
        # left side
        i = 1
        start_y = (height+border_y*2-(self.hl-1)*line_y)/2
        for d in self.left:
            for s in self.left[d]:
                direction, width_str, signal_color = self.left[d][s]
                signal_name = ("" if d[0]=='_' else d + '_') + s + width_str
                self.cv.create_text(border_x+20,start_y + i*line_y,
                                    text=signal_name,fill =signal_color,
                                    anchor = "w",font=('Courier', 15))
                arrow_opt = LAST if direction=='input' else (FIRST if direction=='output' else BOTH)
                self.cv.create_line(10,start_y + i*line_y,border_x,start_y + i*line_y,
                                    width=line_width, fill=signal_color, arrow=arrow_opt)
                i = i+1
            i=i+1
                
        # right side
        i = 1
        start_y = (height+border_y*2-(self.hr-1)*line_y)/2
        for d in self.right:
            for s in self.right[d]:
                direction, width_str, signal_color = self.right[d][s]
                signal_name = ("" if d[0]=='_' else d + '_') + s + width_str
                self.cv.create_text(width+border_x-20,start_y + i*line_y,
                                    text=signal_name,fill =signal_color,
                                    anchor = "e",font=('Courier', 15))
                arrow_opt = FIRST if direction=='input' else (LAST if direction=='output' else BOTH)
                self.cv.create_line(width+2*border_x-10,start_y + i*line_y,
                                    width+border_x,start_y + i*line_y,
                                    width=line_width, fill=signal_color, arrow=arrow_opt)
                i = i+1
            i=i+1

g = painter()
