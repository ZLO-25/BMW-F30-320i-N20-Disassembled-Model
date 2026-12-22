"""
環境照片處理：倉庫全景 HDR（Poly Haven CC0，經 npm @pmndrs/assets）→ 網站用的兩個檔案

    warehouse_src.exr ─┬─► public/env/warehouse.exr      反射與光線用：牆和地面調暗、天花板的燈調亮
                       │                                （原照片四面牆和天花板一樣亮，白車會沒有明暗、看不出曲面）
                       └─► public/env/warehouse_bg.webp   背景用：放大、平滑，像鏡頭對焦在車上、背景稍微失焦

用法：python scripts/blender/make_backdrop.py <原始檔.exr>
      之後要重跑 bake_ground_shadow.py（影子用同一張光）
"""
import bpy, os, sys
import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter, gaussian_filter1d, zoom

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')); D = os.path.join(ROOT, 'public', 'env')
im = bpy.data.images.load(os.path.abspath(sys.argv[1])); w, h = im.size
a = np.array(im.pixels[:], 'f').reshape(h, w, 4)[::-1, :, :3]; a = np.maximum(a, 0)

# ── 光線 ──
WALL, CEIL, GROUND, SIDE = .38, 1.25, .40, .13
el = 90 - (np.arange(h) + .5) / h * 180                 # 仰角（度）：正 = 天花板
g = np.interp(el, [-90, -8, 0, 14, 34, 90], [GROUND, GROUND, WALL, WALL, CEIL, CEIL])[:, None, None]
gray = a.mean(2, keepdims=True); b = (gray + (a - gray) * .55) * g   # 顏色淡一點，白車才不會被牆染黃
# 原照片一邊是整排窗、一邊是暗牆，車的兩側會差一倍以上；把 35° 以下的每個方位拉到差不多亮，留一點差別
low = el < 35; p = b.mean(2); c = np.cos(np.radians(el))[:, None]; az = (p * c)[low].sum(0) / c[low].sum()
az = gaussian_filter1d(az, w / 16, mode='wrap'); k = (SIDE / az) ** .9; b = b * np.where(low[:, None], np.interp(el, [22, 35], [1, 0])[:, None] * (k - 1) + 1, 1)[..., None]
o = np.ones((h, w, 4), 'f'); o[..., :3] = b
n = bpy.data.images.new('light', w, h, float_buffer=True, alpha=False); n.pixels = o[::-1].ravel().tolist()
s = bpy.context.scene.render.image_settings; s.file_format = 'OPEN_EXR'; s.color_depth = '16'; s.exr_codec = 'DWAB'; s.color_mode = 'RGB'
bpy.context.scene.view_settings.view_transform = 'Raw'
out = os.path.join(D, 'warehouse.exr'); n.save_render(out); print('LIGHT', b.mean().round(3), b.max().round(1), os.path.getsize(out) // 1024, 'KB')

# ── 背景 ──
WHITE = 4.0                                             # 這個亮度以上算純白（燈管）
b = np.minimum(a, WHITE); pad = 16; b = np.concatenate([b[:, -pad:], b, b[:, :pad]], 1)   # 左右相接
b = np.stack([gaussian_filter(zoom(np.sqrt(b[..., k]), 4, order=3), 3.0) for k in range(3)], -1) ** 2
b = np.clip(b[:, pad * 4:-pad * 4] / WHITE, 0, 1)
s = np.where(b <= .0031308, b * 12.92, 1.055 * b ** (1 / 2.4) - .055)
out = os.path.join(D, 'warehouse_bg.webp'); Image.fromarray((s * 255 + np.random.default_rng(1).uniform(0, 1, s.shape)).clip(0, 255).astype('uint8')).save(out, quality=86)
print('BACKDROP', s.shape, os.path.getsize(out) // 1024, 'KB')
