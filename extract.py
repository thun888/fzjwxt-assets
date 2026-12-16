# -*- coding: utf-8 -*-
"""
从 HAR 文件中提取静态资源到 assets/ 目录，并重新生成 rules.json。

规则：
  * 只以源站（jwxt.gzhu.edu.cn）的请求为准，fzjwxt-assets.hzchu.top 的响应仅作参照；
  * js / css / 图片 / 字体按 basename 落到 assets/<类型>/ 下；
  * 若某个 css 用相对路径引用了它（如 zftal-ui.css 里 @import 的 font-awesome、
    error/ico_data.png 等），则按引用路径存放，保证浏览器能直接取到；
  * 同名但内容不同的文件（如两个 index.js、bootbox 与 jqGrid 的 zh_CN.js）会自动
    加目录前缀区分；已经在用的那个保持原名，避免线上映射失效。

用法：
    python extract.py             # 写文件 + 生成 rules.json
    python extract.py --dry-run   # 只报告，不写任何文件
"""
import base64
import glob
import hashlib
import json
import os
import re
import sys
from urllib.parse import urlsplit, urljoin

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
HAR_DIR = os.path.dirname(SCRIPT_DIR)
RULES_FILE = os.path.join(SCRIPT_DIR, "rules.json")
GROUP_NAME = "教务系统"
TARGET_DOMAIN = "https://fzjwxt-assets.hzchu.top"
ASSET_HOST = "fzjwxt-assets.hzchu.top"      # 资源服务器自身域名，不作为规则来源
CODE_EXT = {".js": "js", ".css": "css"}
SKIP_EXT = {".html", ".htm", ".json", ".ico", ".map", ""}
GENERIC_DIRS = {"lang", "css", "js", "images", "img", "fonts", "font",
                "plugins", "assets", "static", "dist", "src", "comm"}

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def md5(data):
    return hashlib.md5(data).hexdigest()


def local_path(rel):
    return os.path.join(SCRIPT_DIR, rel.replace("/", os.sep))


# ---------------------------------------------------------------- HAR 解析
def load_entries():
    out = []
    for path in sorted(glob.glob(os.path.join(HAR_DIR, "*.har"))):
        with open(path, "r", encoding="utf-8") as f:
            har = json.load(f)
        for entry in har.get("log", {}).get("entries", []):
            out.append((os.path.basename(path), entry))
    return out


def entry_body(entry):
    """响应体 -> bytes；非 200 或没有 body 返回 None。"""
    if entry.get("response", {}).get("status") != 200:
        return None
    content = entry.get("response", {}).get("content", {})
    text = content.get("text")
    if text is None:
        return None
    if content.get("encoding") == "base64":
        return base64.b64decode(text)
    return text.encode("utf-8")


def kind_of(path):
    ext = os.path.splitext(path)[1].lower()
    if ext in CODE_EXT:
        return CODE_EXT[ext]
    if ext in SKIP_EXT:
        return None
    parts = [p for p in path.split("/") if p]
    for anchor in ("images", "fonts"):
        if anchor in parts:
            return anchor
    return None


# ------------------------------------------------- css 里 url() 的引用路径
def css_refs(css_texts):
    """basename -> 浏览器在资源服务器上实际请求的路径。"""
    refs = {}
    for text in css_texts:
        for ref in re.findall(r'url\((?:"|\')?([^)"\']+)', text):
            if ref.startswith("data:"):
                continue
            ref = ref.split("#")[0].split("?")[0]
            full = urljoin(TARGET_DOMAIN + "/css/", ref)
            rel = urlsplit(full).path.lstrip("/")
            if not rel or rel.startswith(("images/", "fonts/", "css/")):
                base = rel.rsplit("/", 1)[-1]
                refs.setdefault(base, rel)
    return refs


# ------------------------------------------------------------ 命名与去冲突
def ancestors(url):
    return [p for p in urlsplit(url).path.split("/")[:-1] if p]


def unique_name(pths, base, taken):
    for depth in range(len(pths) - 1, -1, -1):
        d = pths[depth]
        if d.lower() in GENERIC_DIRS:
            continue
        cand = "%s_%s" % (d, base)
        if cand not in taken:
            return cand
    raise RuntimeError("无法为 %s 生成唯一名称" % base)


def resolve_targets(items):
    """给每个资源确定 assets 下的相对路径，同名不同内容的加目录前缀。"""
    taken = {}                                   # 相对路径 -> item
    groups = {}
    for it in items:
        groups.setdefault(it["base"], []).append(it)

    for base, group in groups.items():
        group.sort(key=lambda g: g["order"])
        if len({md5(g["data"]) for g in group}) == 1:      # 内容一致，共用
            for g in group:
                rel = g["ref"] or "%s/%s" % (g["kind"], base)
                g["target"] = rel
                taken.setdefault(rel, g)
            continue

        # 同名不同内容：已经部署过的那个保持原名，其余加目录前缀
        keeper = None
        for g in group:
            p = local_path("%s/%s" % (g["kind"], base))
            if os.path.exists(p) and md5(open(p, "rb").read()) == md5(g["data"]):
                keeper = g
                break
        for g in group:
            if g is keeper:
                rel = g["ref"] or "%s/%s" % (g["kind"], base)
            else:
                name = unique_name(ancestors(g["url"]), base,
                                   set(taken) | {x["target"] for x in group if "target" in x})
                rel = "%s/%s" % (g["kind"], name)
            g["target"] = rel
            taken.setdefault(rel, g)
    return items


# ---------------------------------------------------------------- 收集资源
def collect():
    items, seen = [], set()
    for har_name, entry in load_entries():
        url = entry.get("request", {}).get("url")
        if not url:
            continue
        clean = url.split("?", 1)[0]
        if urlsplit(clean).netloc == ASSET_HOST:
            continue
        path = urlsplit(clean).path
        data = entry_body(entry)
        if data is None:
            continue
        kind = kind_of(path)
        if not kind:
            continue
        base = path.rsplit("/", 1)[-1]
        if (clean, kind, base) in seen:
            continue
        seen.add((clean, kind, base))
        items.append({"har": har_name, "url": clean, "kind": kind,
                      "base": base, "data": data, "order": len(items)})

    css_texts = [i["data"].decode("utf-8", "ignore") for i in items if i["kind"] == "css"]
    for root, _, files in os.walk(local_path("css")):
        for fn in files:
            with open(os.path.join(root, fn), "r", encoding="utf-8", errors="ignore") as f:
                css_texts.append(f.read())
    refs = css_refs(css_texts)
    for it in items:
        # 只有图片/字体才按 css 里的相对引用路径存放；js/css 一律平铺，
        # 与现有规则保持一致（css 之间的相互引用靠重定向规则解决）
        it["ref"] = refs.get(it["base"]) if it["kind"] in ("images", "fonts") else None
    return resolve_targets(items)


# ---------------------------------------------------------------- 写文件
def write_files(items, dry_run):
    created, updated, unchanged = [], [], []
    for it in items:
        dest = local_path(it["target"])
        if os.path.exists(dest):
            if open(dest, "rb").read() == it["data"]:
                unchanged.append(it["target"])
                continue
            updated.append(it["target"])
        else:
            created.append(it["target"])
        if not dry_run:
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with open(dest, "wb") as f:
                f.write(it["data"])
    return created, updated, unchanged


# ------------------------------------------------------------ rules.json
def build_rule(it):
    return {
        "enable": True,
        "group": GROUP_NAME,
        "ruleType": "redirect",
        "isFunction": False,
        "code": "",
        "forceRunner": "auto",
        "name": it["target"].rsplit("/", 1)[-1],
        "condition": {"urlPrefix": it["url"]},
        "to": "%s/%s" % (TARGET_DOMAIN, it["target"]),
        "encoding": "UTF-8",
    }


def build_rules(items):
    """源站 js/css/图片/字体 -> 资源服务器。"""
    rules, seen = [], set()
    for it in items:
        if it["url"] in seen:
            continue
        seen.add(it["url"])
        rules.append(build_rule(it))
    return rules


def load_preserved():
    """读取现有 rules.json（手工维护的规则会被保留）。"""
    if not os.path.exists(RULES_FILE):
        return []
    with open(RULES_FILE, "r", encoding="utf-8") as f:
        return json.load(f).get("request", [])


def merge_rules(existing, generated):
    """
    按 condition.urlPrefix 合并：HAR 生成的规则覆盖同 URL 的旧规则（修正映射），
    新 URL 追加到末尾，其余手工规则原样保留，不删任何东西。
    """
    index = {}
    for i, r in enumerate(existing):
        index.setdefault(r.get("condition", {}).get("urlPrefix"), i)
    out = list(existing)
    added, updated = [], []
    for rule in generated:
        url = rule["condition"]["urlPrefix"]
        if url in index:
            i = index[url]
            if out[i] != rule:
                updated.append((url, out[i].get("to"), rule["to"]))
            out[i] = rule
        else:
            index[url] = len(out)
            out.append(rule)
            added.append(url)
    return out, added, updated


def prune_rules(rules):
    """去掉「条件 == 目标」的空转规则（多为按已重定向请求生成的垃圾规则）。"""
    keep, dropped = [], []
    for r in rules:
        url = r.get("condition", {}).get("urlPrefix", "")
        if url and url == r.get("to"):
            dropped.append(url)
        else:
            keep.append(r)
    return keep, dropped


def order_rules(merged, generated):
    """HAR 生成的规则按抓取顺序排在前面，手工规则排在后面，保证输出稳定。"""
    urls = {r["condition"]["urlPrefix"] for r in generated}
    return ([r for r in merged if r.get("condition", {}).get("urlPrefix") in urls]
            + [r for r in merged if r.get("condition", {}).get("urlPrefix") not in urls])


def check_rules(rules):
    """挑出有问题的规则：目标文件不存在 / 自映射 / 同 URL 重复。"""
    missing, selfmap, dup = [], [], []
    seen = set()
    for r in rules:
        url = r.get("condition", {}).get("urlPrefix", "")
        to = r.get("to", "")
        if url in seen:
            dup.append(url)
        seen.add(url)
        if url and url == to:
            selfmap.append(url)                       # 空转规则
        if to.startswith(TARGET_DOMAIN + "/"):
            rel = to[len(TARGET_DOMAIN) + 1:]
            if not os.path.exists(local_path(rel)):
                missing.append((url, rel))
    return missing, selfmap, dup


# ------------------------------------------------------ css 引用完整性检查
def missing_refs(rules):
    """css 里 url() 引用的资源，看看本地有没有、有没有规则兜底。"""
    have = set()
    for d in ("js", "css", "images", "fonts"):
        for root, _, files in os.walk(local_path(d)):
            for fn in files:
                have.add(os.path.relpath(os.path.join(root, fn), SCRIPT_DIR)
                         .replace("\\", "/"))
    # 规则目标里存在的文件，也算“有”
    covered = {}
    for r in rules:
        to = r.get("to", "")
        if to.startswith(TARGET_DOMAIN + "/"):
            covered[to[len(TARGET_DOMAIN) + 1:]] = r

    missing, external = set(), set()
    for rel in sorted(have):
        if not rel.endswith(".css"):
            continue
        with open(local_path(rel), "r", encoding="utf-8", errors="ignore") as f:
            text = f.read()
        for ref in re.findall(r'url\((?:"|\')?([^)"\']+)', text):
            if ref.startswith("data:"):
                continue
            if urlsplit(ref).netloc and urlsplit(ref).netloc != ASSET_HOST:
                external.add("%s  (%s)" % (ref, rel))     # 写死的外链，如内网 IP
                continue
            ref = ref.split("#")[0].split("?")[0]
            target = urlsplit(urljoin(TARGET_DOMAIN + "/css/", ref)).path.lstrip("/")
            if not target or target in have:
                continue
            hit = covered.get(target)
            if hit is None:                               # 同名文件被规则指到别处也算覆盖
                hit = next((r for t, r in covered.items()
                            if t.rsplit("/", 1)[-1] == target.rsplit("/", 1)[-1]), None)
            if hit is None:
                missing.add(target)
    return sorted(missing), sorted(external)


def main():
    dry_run = "--dry-run" in sys.argv
    items = collect()
    created, updated, unchanged = write_files(items, dry_run)

    print("扫描 HAR：%d 个静态资源" % len(items))
    for rel in created:
        print("  [新增] %s" % rel)
    for rel in updated:
        print("  [更新] %s" % rel)
    print("  [一致] %d 个文件无变化" % len(unchanged))

    by_base = {}
    for it in items:
        by_base.setdefault(it["base"], []).append(it)
    for base, group in by_base.items():
        if len({md5(g["data"]) for g in group}) > 1:
            print("  [同名分流] %s" % base)
            for g in sorted(group, key=lambda x: x["order"]):
                print("       %-70s -> %s" % (g["url"], g["target"]))

    existing = load_preserved()
    generated = build_rules(items)
    rules, added, updated = merge_rules(existing, generated)
    if "--keep-all" not in sys.argv:
        rules, dropped = prune_rules(rules)
    else:
        dropped = []
    rules = order_rules(rules, generated)
    if not dry_run:
        with open(RULES_FILE, "w", encoding="utf-8") as f:
            json.dump({"request": rules, "sendHeader": [],
                       "receiveHeader": [], "receiveBody": []},
                      f, ensure_ascii=False, indent=2)
    print("\n规则：新增 %d 条，修正 %d 条，清理空转 %d 条，共 %d 条%s"
          % (len(added), len(updated), len(dropped), len(rules),
             "" if dry_run else " -> " + os.path.basename(RULES_FILE)))
    for url, old_to, new_to in updated:
        print("  [修正] %s\n         %s -> %s" % (url, old_to, new_to))
    for url in added:
        print("  [新增] %s" % url)

    rule_missing, selfmap, dup = check_rules(rules)
    if selfmap:
        print("\n自映射规则（条件与目标都是资源服务器，等于空转）：%d 条" % len(selfmap))
    if dup:
        print("\n条件重复的规则：%s" % ", ".join(dup))
    if rule_missing:
        print("\n规则指向的资源服务器文件本地没有（上传前会 404）：")
        for url, rel in rule_missing:
            print("  %s  <- %s" % (rel, url))

    missing, external = missing_refs(rules)
    if external:
        print("\nCSS 里写死的外链（不会走重定向，建议改成相对路径）：")
        for m in external:
            print("  %s" % m)
    if missing:
        print("\nCSS 引用但 assets/ 里仍没有（HAR 中也没抓到，需要从原站补）：")
        for m in missing:
            print("  %s" % m)


if __name__ == "__main__":
    main()
