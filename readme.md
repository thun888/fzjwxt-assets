## 方正教务系统静态文件

教务系统我求你别卡了😥

## 用法

```bash
python extract.py            # 从上级目录的 *.har 提取静态资源，并重新生成 rules.json
python extract.py --dry-run  # 只报告，不写文件
```

约定：

- js / css / 图片 / 字体分别落到 `js/`、`css/`、`images/`、`fonts/`
- css 里用相对路径引用的资源（`images/error/ico_data.png`、font-awesome 等）按引用路径存放，
  这样从资源服务器加载 css 时相对路径也能对上
- 同名但内容不同的文件自动加目录前缀（`jqGrid_zh_CN.js`、`dynaForm_index.js` …），
  已经在线上在用的那个保持原名
- `rules.json` 中图片类规则是手工维护的，extract.py 只生成 js/css 规则并保留其余规则
- 提取完把 `assets/` 同步到 https://fzjwxt-assets.hzchu.top

`trasform.py` 是旧版（只认 js/css，同名文件会互相覆盖），保留备用。
