from PIL import Image
import nab_core as C

def doc():
    d=C.Document(); l=d.add(Image.new("RGB",(200,150),(200,100,50)),"base"); return d,l
RECT={"type":"rect","x1":10,"y1":10,"x2":90,"y2":90}

def test_brush_modes():
    for m in ["smudge","dodge","burn","sponge","sponge-desat","art-history","pattern","mixer"]:
        d,l=doc(); assert d.op_brush_mode(l.id,RECT,m,(0,0,255))
def test_opacity_blend_adjustment():
    d,l=doc(); d.set_opacity_blend(l.id,0.5,"multiply"); assert l.opacity==0.5 and l.blend=="multiply"
    a=d.add_adjustment(l.id,{"type":"invert"}); assert a.kind=="adjust"
    assert d.stitched().size==(200,150)
    d.undo(); assert len(d.layers)==1
def test_path_custom_perspective_content_slice():
    d,l=doc()
    assert d.op_path(l.id,[{"p":[10,10],"out":[80,0]},{"p":[160,120],"in":[90,140]}],(0,0,0),4)
    assert d.op_custom_shape(l.id,"heart",20,20,120,120,(255,0,0))
    assert d.op_custom_shape(l.id,"arrow",20,20,180,80,(0,255,0))
    assert d.op_perspective(l.id,[[10,10],[190,0],[180,140],[0,150]])
    assert d.op_content_move(l.id,RECT,30,20)
    n=d.op_slice(l.id,RECT); assert n and n.name=="Slice"
def test_history_and_rotate_move():
    d,l=doc(); d.op_brush_mode(l.id,RECT,"dodge")
    assert "Dodge brush" in d.history_list()["undo"]
    assert d.op_move_selection(l.id,RECT,0,0,1,True,45)
