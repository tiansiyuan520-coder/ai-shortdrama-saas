# 交互改造第 2 批视觉风格素材清单

## 1. 结论与边界

- 日期：2026-12-01（Asia/Shanghai）
- 素材来源：用户提供的项目原型目录 `D:\AI片场\prototype\assets\looks`
- 使用范围：仅用于本阶段开发期视觉风格库和交互验收。
- 授权状态：全部为 `USER_PROVIDED_PROTOTYPE_COMMERCIAL_CLEARANCE_PENDING`。
- 重要边界：用户提供项目原型素材不等于已完成商业授权、著作权链或模特/肖像/商标审查。商用前必须替换或完成独立法律与素材来源复核。
- 本批未调用图片或视频模型，未生成新画面，未把原始多 MB 图片加入仓库。
- `original/` 原图未入库。仓库只保留由原图生成的 Web 压缩封面、完整预览和 3 张参考图。

机器可读清单：

- [素材逐文件清单与 SHA-256](../verification/phase-ui/batch2/style-assets-manifest.json)

## 2. Web 衍生素材规格

每个风格目录包含 5 个 JPG：

| 文件              | 用途                 | 输出尺寸  | 数据库角色                      |
| ----------------- | -------------------- | --------- | ------------------------------- |
| `cover.jpg`       | 风格卡主封面         | 960×640   | `COVER`                         |
| `preview.jpg`     | 完整样例大图预览     | 1600×1067 | 由封面记录的 `preview_url` 引用 |
| `reference-1.jpg` | 角色、造型与动作参考 | 480×480   | `CHARACTER`                     |
| `reference-2.jpg` | 场景、空间与构图参考 | 480×480   | `SCENE`                         |
| `reference-3.jpg` | 氛围、光线与材质参考 | 480×480   | `ATMOSPHERE`                    |

总计：

- 16 个风格目录；
- 80 个 Web JPG；
- 7,244,847 bytes；
- 80 个 SHA-256 互不重复；
- 仓库路径：`frontend/public/style-assets/<style-key>/`。

## 3. 逐风格来源

所有原始文件均为 1881×1254 JPEG，目录为 `D:\AI片场\prototype\assets\looks\original\`。

| 风格 Key                | 制作类型     | 原始文件              | 原始 SHA-256                                                       | Web 衍生文件                        | 分类复核                                               | 授权状态                                               |
| ----------------------- | ------------ | --------------------- | ------------------------------------------------------------------ | ----------------------------------- | ------------------------------------------------------ | ------------------------------------------------------ |
| `live-noir`             | LIVE_ACTION  | `noir.jpg`            | `266203fb7fc572fb9004ecbd72fa93b01960b50ad0f149f832a77088bbada646` | `cover/preview/reference-1/2/3.jpg` | 真人都市悬疑视觉样例                                   | `USER_PROVIDED_PROTOTYPE_COMMERCIAL_CLEARANCE_PENDING` |
| `live-golden-romance`   | LIVE_ACTION  | `golden-hour.jpg`     | `d2033f7cb0acfb0d7b07a9244f0d3e4e23eeaf7d159204bf08aa264ee231410b` | `cover/preview/reference-1/2/3.jpg` | 真人都市暖光样例                                       | `USER_PROVIDED_PROTOTYPE_COMMERCIAL_CLEARANCE_PENDING` |
| `live-family-realism`   | LIVE_ACTION  | `family-warm.jpg`     | `4321244a92a98988ae7d2d3fc67c9e84a51445f47d564c44456b8a79426ae89a` | `cover/preview/reference-1/2/3.jpg` | 真人家庭生活流样例                                     | `USER_PROVIDED_PROTOTYPE_COMMERCIAL_CLEARANCE_PENDING` |
| `live-hk-retro`         | LIVE_ACTION  | `hk-retro.jpg`        | `5b373ccd9e34a8932ca73b9571e6befbb8fc7fa44c21e35c89a04e95882b0597` | `cover/preview/reference-1/2/3.jpg` | 真人港风年代样例                                       | `USER_PROVIDED_PROTOTYPE_COMMERCIAL_CLEARANCE_PENDING` |
| `anime2d-healing`       | ANIME_2D     | `anim-jp-heal.jpg`    | `d738c56fd9d42b6c18a0f54899b54ab6a57749bc8769ac873c3185a9a0a4b28b` | `cover/preview/reference-1/2/3.jpg` | 二维日系治愈样例                                       | `USER_PROVIDED_PROTOTYPE_COMMERCIAL_CLEARANCE_PENDING` |
| `anime2d-ink`           | ANIME_2D     | `anim-ink.jpg`        | `4b686fc039e4b2f20a99136a2fa6dbf9cd2e19973affb75dcf39a7c57c877c1e` | `cover/preview/reference-1/2/3.jpg` | 二维水墨国风样例                                       | `USER_PROVIDED_PROTOTYPE_COMMERCIAL_CLEARANCE_PENDING` |
| `anime2d-dark-fantasy`  | ANIME_2D     | `anim-dark.jpg`       | `0d51f1e0c0f0719f264ce79810f0ad288623ecbb3b9148375ad00c97c32cf0f7` | `cover/preview/reference-1/2/3.jpg` | 二维暗黑都市样例                                       | `USER_PROVIDED_PROTOTYPE_COMMERCIAL_CLEARANCE_PENDING` |
| `anime2d-guofeng`       | ANIME_2D     | `anim-guofeng.jpg`    | `fc275a45115043b13de2a8a4be814842436c38c6846912c00f04f87369229041` | `cover/preview/reference-1/2/3.jpg` | 二维国风绢彩样例                                       | `USER_PROVIDED_PROTOTYPE_COMMERCIAL_CLEARANCE_PENDING` |
| `anime3d-xianxia`       | ANIME_3D     | `anim3d-xian.jpg`     | `84e2f9dc6093a57ad1a1ab19d9ddaa951af8f09f8ee008937ef3ad93f4ea3f19` | `cover/preview/reference-1/2/3.jpg` | 人工目检三维角色、PBR 绢纱、金属和体积云光；不是二维图 | `USER_PROVIDED_PROTOTYPE_COMMERCIAL_CLEARANCE_PENDING` |
| `anime3d-battle`        | ANIME_3D     | `anim3d-battle.jpg`   | `976533107694cd42d27908ef91a021916553a9fd0ddf1ca12debf00a06251567` | `cover/preview/reference-1/2/3.jpg` | 人工目检三维角色、硬表面和体积粒子；不是二维图         | `USER_PROVIDED_PROTOTYPE_COMMERCIAL_CLEARANCE_PENDING` |
| `anime3d-cute`          | ANIME_3D     | `anim3d-cute.jpg`     | `7765767b5b0097352f30d307fac211b3de6839756c13e36943b997865e1ff712` | `cover/preview/reference-1/2/3.jpg` | 人工目检三维绒毛材质、体积和全局光；不是二维图         | `USER_PROVIDED_PROTOTYPE_COMMERCIAL_CLEARANCE_PENDING` |
| `anime3d-urban`         | ANIME_3D     | `anim3d-urban.jpg`    | `2a02289e5c1654c8c06e3cbd9df00cf96fc8155fded3b49150aa9b62e8871f00` | `cover/preview/reference-1/2/3.jpg` | 人工目检三维人物、玻璃反射与城市空间；不是二维图       | `USER_PROVIDED_PROTOTYPE_COMMERCIAL_CLEARANCE_PENDING` |
| `motion-guofeng-action` | MOTION_COMIC | `anim-cn-fantasy.jpg` | `689d186ccbcfb01965dbb5f1cfd3de93140ec6f037b5fb52dfd0f2b91ec44b0c` | `cover/preview/reference-1/2/3.jpg` | 二维漫画分格与动作光效；不代表已生成动态视频           | `USER_PROVIDED_PROTOTYPE_COMMERCIAL_CLEARANCE_PENDING` |
| `motion-romance`        | MOTION_COMIC | `anim-otome.jpg`      | `f6fe57bf3f309865b2fb0d740ba57dc4a203abe3bd8f4de8f7e2301bf593dd9d` | `cover/preview/reference-1/2/3.jpg` | 二维言情条漫；不代表已生成动态视频                     | `USER_PROVIDED_PROTOTYPE_COMMERCIAL_CLEARANCE_PENDING` |
| `motion-urban-mystery`  | MOTION_COMIC | `anim-kr-urban.jpg`   | `f3d1286b47fa93114070f6b34f436bfa19758cb0054e8e69d29d820550aadc88` | `cover/preview/reference-1/2/3.jpg` | 二维都市悬疑漫画；不代表已生成动态视频                 | `USER_PROVIDED_PROTOTYPE_COMMERCIAL_CLEARANCE_PENDING` |
| `motion-comedy`         | MOTION_COMIC | `anim-chibi.jpg`      | `2c8f7c5582fdb7096aac14432415f4a1b9e2fb2903874a381959065e03809b11` | `cover/preview/reference-1/2/3.jpg` | 二维扁平轻喜剧漫画；不代表已生成动态视频               | `USER_PROVIDED_PROTOTYPE_COMMERCIAL_CLEARANCE_PENDING` |

## 4. 使用与替换规则

1. 风格目录中的来源、原始路径、原始 SHA-256、输出文件 SHA-256、用途和授权状态同时保存在 PostgreSQL `style_catalog_media` 与机器清单中。
2. 3D 卡只使用人工分类为三维视觉的 `anim3d-*` 来源；没有把任何 `anim*` 二维图当成 3D。
3. 3D 视觉样例的原始生成工具、模型和素材权利链未获提供，因此状态只写“开发期样例/待复核”，不写“已获商业授权”或“真实 3D 渲染已完成”。
4. 动态漫卡只表示二维画面和分格方向，不表示已生成动作、视频或正式动画成片。
5. 商用发布前必须逐份替换或完成来源、著作权、肖像权、商标权和 AI 生成素材适用规则复核，并同步更新数据库授权状态。
