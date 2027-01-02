from PIL import Image
import nab_core

def doc():
    d = nab_core.Document()
    d.add(Image.new("RGB", (120, 90), (200, 200, 200)), "Clip", checkpoint=False)
    return d, d.layers[0]

def test_paint_and_pick():
    d, l = doc()
    assert d.op_paint(l.id, {"type": "stroke", "points": [[10, 10], [60, 10]], "width": 8}, (255, 0, 0))
    assert d.op_pick(l.id, 35, 10) == (255, 0, 0)

def test_bucket_gradient_shape_heal():
    d, l = doc()
    assert d.op_bucket(l.id, 110, 80, (0, 0, 255))
    assert d.op_pick(l.id, 110, 80) == (0, 0, 255)
    assert d.op_gradient(l.id, 0, 0, 120, 0, (0, 0, 0), (255, 255, 255))
    assert d.op_shape(l.id, "ellipse", 10, 10, 60, 50, (0, 255, 0))
    assert d.op_pick(l.id, 35, 30) == (0, 255, 0)
    assert d.op_shape(l.id, "line", 0, 80, 120, 80, (0, 0, 0), 3)
    assert d.op_heal(l.id, {"type": "stroke", "points": [[20, 20], [40, 20]], "width": 10})

def test_adjustment_filters():
    d, l = doc()
    for name in ("blur", "saturation", "hue", "invert", "flip"):
        assert d.op_filter(l.id, name)
