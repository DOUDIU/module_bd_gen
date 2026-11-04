import io
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, Rectangle, ArrowStyle

from module_bd_gen import draw_block_diagram, parse_verilog


def signal(name, direction='input', side='left', group=0, color='#123456'):
    return dict(name=name, type=direction, position=side, group_id=group, color=color, size='')


class RenderingTests(unittest.TestCase):
    def tearDown(self):
        plt.close('all')

    def test_returns_saveable_figure_without_showing(self):
        with patch.object(plt, 'show', side_effect=AssertionError('unexpected window')):
            fig = draw_block_diagram([], 'empty', show=False)
            output = io.BytesIO()
            fig.savefig(output, format='png')
        self.assertTrue(output.getvalue().startswith(b'\x89PNG'))
        self.assertIn('empty', [t.get_text() for t in fig.axes[0].texts])

    def test_default_call_previews(self):
        # 只有 GUI 的外部窗口调用使用替身；图形仍由真实渲染器构建。
        with patch.object(plt, 'show') as show:
            fig = draw_block_diagram([], 'empty')
        self.assertIsNotNone(fig)
        show.assert_called_once_with()

    def test_long_names_and_dense_ports_stay_inside_canvas(self):
        ports = [signal('port_' + 'x'*80 + str(i), group=i//10) for i in range(100)]
        fig = draw_block_diagram(ports, 'module_'+'M'*80, show=False)
        fig.canvas.draw()
        renderer = fig.canvas.get_renderer()
        bboxes = [t.get_window_extent(renderer) for t in fig.axes[0].texts]
        for bbox in bboxes:
            self.assertGreaterEqual(bbox.x0, 0)
            self.assertGreaterEqual(bbox.y0, 0)
            self.assertLessEqual(bbox.x1, fig.bbox.width)
            self.assertLessEqual(bbox.y1, fig.bbox.height)
        labels = [t for t in fig.axes[0].texts if t.get_gid() == 'port-label']
        boxes = [t.get_window_extent(renderer) for t in labels]
        self.assertEqual(len(boxes), 100)
        for upper, lower in zip(boxes, boxes[1:]):
            self.assertGreater(upper.y0, lower.y1)
        rect = next(p for p in fig.axes[0].patches if isinstance(p, Rectangle))
        module = next(t for t in fig.axes[0].texts if t.get_gid() == 'module-name')
        outer, inner = rect.get_window_extent(renderer), module.get_window_extent(renderer)
        self.assertTrue(outer.contains(inner.x0, inner.y0))
        self.assertTrue(outer.contains(inner.x1, inner.y1))

    def test_group_transitions_order_colors_and_literal_dollar(self):
        ports = [signal('a$1', group=1), signal('b',group=0), signal('c',group=1), signal('d',group=1)]
        fig = draw_block_diagram(ports, 'm', show=False)
        labels = [t for t in fig.axes[0].texts if t.get_gid() == 'port-label']
        self.assertEqual([t.get_text() for t in labels], ['a$1', 'b', 'c', 'd'])
        self.assertTrue(all(t.get_color() == '#123456' for t in labels))
        ys = [t.get_position()[1] for t in labels]
        self.assertGreater(ys[0]-ys[1], ys[2]-ys[3])
        self.assertEqual(ys[0]-ys[1], ys[1]-ys[2])
        fig.canvas.draw()
        rect = next(p for p in fig.axes[0].patches if isinstance(p, Rectangle))
        self.assertGreater(ys[-1], rect.get_y())

    def test_all_arrow_directions(self):
        ports = [signal(f'{side}_{direction}', direction, side)
                 for side in ['left','right'] for direction in ['input','output','inout']]
        fig = draw_block_diagram(ports, 'm', show=False)
        arrows = [p for p in fig.axes[0].patches if isinstance(p, FancyArrowPatch)]
        self.assertEqual(len(arrows), 6)
        for port, arrow in zip(ports, arrows):
            start, end = arrow._posA_posB
            if port['type'] == 'inout':
                self.assertIsInstance(arrow.get_arrowstyle(), ArrowStyle.CurveFilledAB)
            else:
                self.assertIsInstance(arrow.get_arrowstyle(), ArrowStyle.CurveFilledB)
                points_right = end[0] > start[0]
                self.assertEqual(points_right,
                                 (port['type']=='input') == (port['position']=='left'))

    def test_vector_backends_can_build_and_export_figures(self):
        for backend in ['svg', 'pdf']:
            with self.subTest(backend=backend):
                code = (f"import matplotlib; matplotlib.use('{backend}'); import io; "
                        "from module_bd_gen import draw_block_diagram; "
                        "fig=draw_block_diagram([], 'empty', show=False); "
                        f"output=io.BytesIO(); fig.savefig(output,format='{backend}'); "
                        "assert len(output.getvalue()) > 100")
                result = subprocess.run([sys.executable,'-c',code],
                    cwd=Path(__file__).resolve().parents[1], capture_output=True,
                    text=True, timeout=30)
                self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == '__main__':
    unittest.main()
