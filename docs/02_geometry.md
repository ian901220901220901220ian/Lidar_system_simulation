# 02 — scene.py + geometry.py（場景與解析 raycasting）

## 座標系
感測器於原點，**+Z 光軸（射向場景，距離為正）**，+X 右，+Y 上，單位 m。
影像列 i 增加對應世界 −Y（向下）。

## 場景資料結構（scene.py）
- `Scene` = `Background` + `List[SceneObject]`
- `ObjectType`：`PLANE`（朝感測器有限平面）/ `BOX`（軸對齊方塊）/ `CYLINDER`（直立圓柱）
- `SceneObject` 欄位：`object_id`、`position`、`size`、`rho_specular`、`rho_diffuse`、`roughness`(Beckmann m)、`name`
  - 反射率 ρ = spec + diff；`is_hr = ρ > 0.7`
  - `object_id`：0=背景，1,2,…=前景
- 工廠函式：`make_plane / make_box / make_cylinder`
- `reflectivity_lookup()` → `(rho_spec, rho_diff, roughness)` 查表陣列（供 optics 向量化）

## raycasting（geometry.py）
全向量化（NumPy），「逐表面算 t → 取最近」合併。

**1. 內參（針孔模型，由 FOV 推導）**
`fx = (W/2)/tan(fov_x/2)`、`fy = (H/2)/tan(fov_y/2)`、`cx=(W−1)/2`、`cy=(H−1)/2`
B3/B4 的 unprojection 也共用此內參。

**2. 子光線**：每 pixel 2×2 偏移 {±0.25}，方向 `d = normalize([(u−cx)/fx, −(v−cy)/fy, 1])`。

**3. 1D 高斯光束**：line-scan 一整列同時照亮，水平能量 `w(j) = exp(−½(u_norm/σ)²)`，中央=1。

**4. Intersection 公式（原點 O=0）**
| 表面 | 公式 | 法向 |
|---|---|---|
| 背景平面 z=Z | t = Z / D_z | (0,0,−1) |
| 有限平面 | t = pz/D_z，命中點需落在矩形內 | (0,0,−1) |
| 方塊（AABB slab） | tmin=max(min(t_lo,t_hi))，tmax=min(max(…))，命中需 tmax≥tmin>0 | 由決定 tmin 的軸，方向 −sign(D) |
| 圓柱（軸∥Y，側面） | 解二次式 a t²+b t+c=0，命中點需落在高度內 | (px−cx, 0, pz−cz) 正規化 |

**5. `RaycastResult`**：`t_hit[H,W,R]`、`hit_normal[H,W,R,3]`、`material_id[H,W,R]`、`ray_dir`、`beam_weight[W]`、`valid`
- `cos_incidence()` = |dot(−ray_dir, normal)|（供 optics）
- `nearest_depth_map()`（子光線取最近，debug 視覺化）

## 驗證
![geometry depth](../results/debug/geometry/debug_geometry_depth.png)

命中率 100%（背景無限平面保證前向光線命中）；方塊角徑、背景 `1/cosθ` 變遠、beam 高斯衰減皆符合理論。

## 設計決策
- 圓柱只算**側面**（不含上下蓋），反光錐以圓柱近似。
- 法向取「朝感測器側（進入面）」；optics 用 `|cos θ|` 故法向正負不影響。
