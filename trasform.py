# -*- coding: utf-8 -*-
"""
旧版规则生成器（保留备用）。

从上级目录的 *.har 提取请求 URL，生成 rules.json 的重定向规则。

与初版的区别：
  * 支持图片 / 字体（原来只认 js / css）；
  * 合并而不是覆盖 —— 按 condition.urlPrefix 合并，HAR 生成的规则修正同 URL 的
    旧规则，新 URL 追加，其余（手工维护的）规则原样保留；
  * 跳过 fzjwxt-assets.hzchu.top 自身的请求，避免生成「条件 == 目标」的空转规则；
  * 跳过本地不存在的目标文件，避免规则指向 404。

用法：
    python trasform.py             # 写 rules.json
    python trasform.py --dry-run   # 只报告，不写文件
"""
import glob
import json
import os
import sys
from urllib.parse import urlsplit

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
HAR_DIR = os.path.dirname(SCRIPT_DIR)
OUTPUT_FILE = os.path.join(SCRIPT_DIR, "rules.json")
GROUP_NAME = "教务系统"
TARGET_DOMAIN = "https://fzjwxt-assets.hzchu.top"
ASSET_HOST = "fzjwxt-assets.hzchu.top"

# 代码类按扩展名直接归类
CODE_EXT = {".js": "js", ".css": "css"}
# 其余静态资源按 URL 路径里的锚点目录归类，锚点缺失时按扩展名兜底
ANCHOR_EXT = {
    ".png": "images", ".jpg": "images", ".jpeg": "images", ".gif": "images",
    ".bmp": "images", ".webp": "images", ".ico": "images",
    ".woff": "fonts", ".woff2": "fonts", ".ttf": "fonts",
    ".eot": "fonts", ".otf": "fonts",
}
ANCHORS = ("images", "fonts", "img", "font")
SKIP_EXT = {".html", ".htm", ".json", ".map", ""}

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def local_path(rel):
    return os.path.join(SCRIPT_DIR, rel.replace("/", os.sep))


def kind_of(path):
    """URL 路径 -> assets 下的子目录；返回 None 表示不处理。"""
    ext = os.path.splitext(path)[1].lower()
    if ext in CODE_EXT:
        return CODE_EXT[ext]
    if ext in SKIP_EXT:
        return None
    parts = [p for p in path.split("/") if p]
    for anchor in ANCHORS:
        if anchor in parts:
            return "images" if anchor in ("images", "img") else "fonts"
    return ANCHOR_EXT.get(ext)


def collect():
    """HAR 里的请求 URL -> 候选规则（只要 URL，不需要响应体）。"""
    items, seen = [], set()
    har_files = sorted(glob.glob(os.path.join(HAR_DIR, "*.har")))
    if not har_files:
        print("未找到 HAR 文件")
        return items
    for har_file in har_files:
        print("处理：%s" % os.path.basename(har_file))
        with open(har_file, "r", encoding="utf-8") as f:
            entries = json.load(f).get("log", {}).get("entries", [])
        for e in entries:
            url = e.get("request", {}).get("url")
            if not url:
                continue
            clean = url.split("?", 1)[0]
            parts = urlsplit(clean)
            if not parts.netloc or parts.netloc == ASSET_HOST:
                continue                      # 资源服务器自身的请求，跳过
            kind = kind_of(parts.path)
            if not kind:
                continue
            if clean in seen:
                continue
            seen.add(clean)
            base = parts.path.rsplit("/", 1)[-1]
            items.append({"url": clean, "kind": kind, "base": base})
    return items


def target_rel(kind, base):
    return "%s/%s" % (kind, base)


def rel_of(rule):
    to = rule.get("to", "")
    return to[len(TARGET_DOMAIN) + 1:] if to.startswith(TARGET_DOMAIN + "/") else ""


def exists(rel):
    return bool(rel) and os.path.exists(local_path(rel))


def build_rule(it):
    rel = target_rel(it["kind"], it["base"])
    return {
        "enable": True,
        "group": GROUP_NAME,
        "ruleType": "redirect",
        "isFunction": False,
        "code": "",
        "forceRunner": "auto",
        "name": it["base"],
        "condition": {"urlPrefix": it["url"]},
        "to": "%s/%s" % (TARGET_DOMAIN, rel),
        "encoding": "UTF-8",
    }, rel


def load_existing():
    if not os.path.exists(OUTPUT_FILE):
        return []
    with open(OUTPUT_FILE, "r", encoding="utf-8") as f:
        return json.load(f).get("request", [])


def merge(existing, generated):
    """
    按 condition.urlPrefix 合并，绝不删除已有规则。

    同名不同内容的资源（bootbox 与 jqGrid 的 zh_CN.js、两个 index.js）在本仓库里
    已经用目录前缀分流好了，而本脚本只看 URL、拿不到响应体，无法判断内容差异，
    所以：已有规则只要目标文件存在就原样保留，不做「修正」；只有全新 URL 才按
    平铺规则新建，且目标被别的 URL 占用时跳过并报告，避免互相覆盖。
    """
    index = {}
    for i, r in enumerate(existing):
        index.setdefault(r.get("condition", {}).get("urlPrefix"), i)

    out = list(existing)
    added, kept, skipped = [], [], []
    claimed = {}                                  # 相对路径 -> 占用它的 url

    # 第一遍：已有规则的目标文件存在 -> 保留，并占住该路径
    for r in out:
        url = r.get("condition", {}).get("urlPrefix", "")
        rel = rel_of(r)
        if exists(rel):
            claimed.setdefault(rel, url)
            kept.append((url, rel))

    # 第二遍：HAR 里没被已有规则覆盖的新 URL
    for rule, rel in generated:
        url = rule["condition"]["urlPrefix"]
        if url in index:
            continue                              # 已有规则，上面处理过了
        if not exists(rel):
            skipped.append(("本地没有 %s" % rel, url))
            continue
        if url == rule["to"]:
            skipped.append(("条件与目标相同（空转）", url))
            continue
        owner = claimed.get(rel)
        if owner and owner != url:
            skipped.append(("同名冲突，%s 已被 %s 占用" % (rel, owner), url))
            continue
        claimed[rel] = url
        index[url] = len(out)
        out.append(rule)
        added.append((url, rel))
    return out, added, kept, skipped


def main():
    dry_run = "--dry-run" in sys.argv
    items = collect()
    generated = [build_rule(it) for it in items]
    existing = load_existing()
    rules, added, kept, skipped = merge(existing, generated)

    by_kind = {}
    for it in items:
        by_kind[it["kind"]] = by_kind.get(it["kind"], 0) + 1
    print("\n扫描到 %d 个源站静态资源：%s"
          % (len(items), "  ".join("%s=%d" % kv for kv in sorted(by_kind.items()))))
    print("规则：新增 %d 条，保留 %d 条，共 %d 条" % (len(added), len(kept), len(rules)))
    for url, rel in added:
        print("  [新增] %s\n         -> %s" % (url, rel))
    if skipped:
        print("\n跳过 %d 条：" % len(skipped))
        for why, url in skipped:
            print("  %-40s %s" % (why, url))
    if not dry_run:
        with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
            json.dump({"request": rules, "sendHeader": [],
                       "receiveHeader": [], "receiveBody": []},
                      f, ensure_ascii=False, indent=2)
        print("\n-> %s" % os.path.basename(OUTPUT_FILE))


if __name__ == "__main__":
    main()
