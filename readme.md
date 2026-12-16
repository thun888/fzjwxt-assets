## 方正教务系统静态文件

教务系统我求你别卡了😥

## 用法

```bash
python extract.py            # 从上级目录的 *.har 提取静态资源，并重新生成 rules.json
python extract.py --dry-run  # 只报告，不写文件
python extract.py --keep-all # 保留空转规则（默认会清掉）
```

约定：

- js / css / 图片 / 字体分别落到 `js/`、`css/`、`images/`、`fonts/`
- js / css 一律平铺；图片、字体若被 css 用相对路径引用（如 `images/error/ico_data.png`），
  按引用路径存放，这样从资源服务器加载 css 时相对路径也能对上
- 同名但内容不同的文件自动加目录前缀（`jqGrid_zh_CN.js`、`dynaForm_index.js` …），
  已经在线上在用的那个保持原名
- `rules.json` 按 `condition.urlPrefix` 合并：同 URL 的用 HAR 结果覆盖（修正映射），
  新 URL 追加，手工维护的规则原样保留；顺序是「HAR 生成的在前，手工的在后」
- 每次运行会删掉「条件 == 目标」的空转规则（把资源服务器自己的 URL 映射到自己，
  多半是把已经重定向过的请求又导进了 HAR），这类规则本身不产生任何效果；
  条件在资源服务器域名上但目标不同的规则（如 font-awesome 的 `@import` 兜底）会保留
- 每次运行都会体检并报告：目标文件本地不存在、条件重复、css 里写死的外链、
  css 引用但还没抓到的资源
- 提取完把 `assets/` 同步到 https://fzjwxt-assets.hzchu.top

`trasform.py` 是旧版（只认 js/css，同名文件会互相覆盖），保留备用。
