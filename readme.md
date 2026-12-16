## 方正教务系统静态文件

教务系统我求你别卡了😥

## 规则文件

拆成两个，互不覆盖：

| 文件 | 内容 | 维护方式 |
| --- | --- | --- |
| `rules.json` | 源站 js / css 的重定向 | 脚本从 HAR 生成，可反复重跑 |
| `rules.manual.json` | 图片 / 字体的重定向 | **纯手工**，脚本不读不写 |

图片字体之所以不走 HAR：css 里 `url()` 引用的图标和字体，很多浏览器压根没请求过
（HAR 里只有 15 个源站图片 URL），自动抓取永远补不齐，只能按
「css 原始路径 + 相对引用」反推源站 URL 手工补。

```
源站  https://jwxt.gzhu.edu.cn/zftal-ui-v5-1.0.2/assets/images/ico1.png
  ->  https://fzjwxt-assets.hzchu.top/images/ico1.png
```

新增一条手工规则的写法：

```json
{
  "enable": true, "group": "教务系统", "ruleType": "redirect",
  "isFunction": false, "code": "", "forceRunner": "auto",
  "name": "ico1.png",
  "condition": { "urlPrefix": "https://jwxt.gzhu.edu.cn/…/images/ico1.png" },
  "to": "https://fzjwxt-assets.hzchu.top/images/ico1.png",
  "encoding": "UTF-8"
}
```

## 用法

```bash
python extract.py             # 从上级目录的 *.har 提取 js/css，重新生成 rules.json
python extract.py --dry-run   # 只报告，不写文件
python extract.py --keep-all  # 保留空转规则（默认会清掉）
```

`extract.py` 只碰 `rules.json`，`rules.manual.json` 全程只读（用于体检报告）。

约定：

- js / css 落到 `js/`、`css/` 并一律平铺；图片字体落到 `images/`、`fonts/`，
  若被 css 用相对路径引用（如 `images/error/ico_data.png`）按引用路径存放，
  这样从资源服务器加载 css 时相对路径也能对上
- 同名但内容不同的文件自动加目录前缀（`jqGrid_zh_CN.js`、`dynaForm_index.js` …），
  已经在线上在用的那个保持原名
- `rules.json` 按 `condition.urlPrefix` 合并：同 URL 的用 HAR 结果覆盖（修正映射），
  新 URL 追加，其余原样保留；顺序是「HAR 生成的在前，手工的在后」
- 每次运行会删掉「条件 == 目标」的空转规则（把资源服务器自己的 URL 映射到自己，
  多半是把已经重定向过的请求又导进了 HAR），这类规则本身不产生任何效果；
  条件在资源服务器域名上但目标不同的规则（如 font-awesome 的 `@import` 兜底）会保留
- 每次运行都会体检并报告：目标文件本地不存在、条件重复、css 里写死的外链、
  css 引用但还没补上的资源
- 改完把 `assets/` 同步到 https://fzjwxt-assets.hzchu.top

## 已知问题

`trasform.py` 是旧版，**别直接跑**，跑一次 rules.json 就废了。实测它会把
73 条正确规则生成成 137 条：

- 不认状态码和响应体，把 HAR 里所有 js/css 请求 URL 都收进来，其中 64 条条件在
  资源服务器域名上、63 条是「条件 == 目标」的空转规则
- 平铺命名导致同名文件互相覆盖，会把这 4 条已经分流好的映射改坏：
  `dynaForm/index.js` 与 `explan/index.js` 都被指到不存在的 `js/index.js`，
  `jqGrid/lang/zh_CN.js` 指到 bootbox 的 `js/zh_CN.js`，
  `validation/lang/zh_CN-min.js` 指到 chosen 的 `js/zh_CN-min.js`
- 整体覆盖 `rules.json`，不做合并

用 `extract.py` 代替。

css 里写死的外链（不会走重定向，建议改成相对路径）：

```css
/* css/multiSelect.css */
url('http://10.71.33.119/zftal-ui-v5-1.0.2/assets/plugins/chosen/images/chosen-sprite.png')
```

原站本身就是 404 的死引用，补不了：`images/ico_tablehead.gif`、
`images/updown_icons.gif`（原站只有 `.png`）、`images/tgtechn.png`。
