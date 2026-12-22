"""
背景照片：public/env/warehouse.exr（512×256 的 HDR，給反射用）→ public/env/warehouse_bg.webp（2048×1024，給背景用）

只做放大、平滑、把燈管的亮度壓到螢幕能顯示的範圍；看起來像鏡頭對焦在車上、背景稍微失焦。
用法：python scripts/blender/make_backdrop.py
"""
import bpy, os
import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter, zoom

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')); D = os.path.join(ROOT, 'public', 'env')
im = bpy.data.images.load(os.path.join(D, 'warehouse.exr')); w, h = im.size
a = np.array(im.pixels[:], 'f').reshape(h, w, 4)[::-1, :, :3]; a = np.maximum(a, 0)
WHITE = 4.0                                             # 這個亮度以上算純白（燈管）
b = np.minimum(a, WHITE); pad = 16; b = np.concatenate([b[:, -pad:], b, b[:, :pad]], 1)   # 左右相接
b = np.stack([gaussian_filter(zoom(np.sqrt(b[..., k]), 4, order=3), 3.0) for k in range(3)], -1) ** 2
b = np.clip(b[:, pad * 4:-pad * 4] / WHITE, 0, 1)
s = np.where(b <= .0031308, b * 12.92, 1.055 * b ** (1 / 2.4) - .055)
out = os.path.join(D, 'warehouse_bg.webp'); Image.fromarray((s * 255 + np.random.default_rng(1).uniform(0, 1, s.shape)).clip(0, 255).astype('uint8')).save(out, quality=86)
print('BACKDROP', s.shape, os.path.getsize(out) // 1024, 'KB')
