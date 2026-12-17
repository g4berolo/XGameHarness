"""Read-only Asset Registry audit. Pass package names, e.g. /Game/Art/MI_Snow.
An empty risk list is not authority to delete an asset or to sign off a delivery.
"""
from collections import deque
import re


def inspect_packages(roots, registry, options, dirty=(), limit=2000):
    if not roots or isinstance(roots, str) or not all(re.fullmatch(r"/Game/[\w/-]+", name) for name in roots):
        raise ValueError("请指定 /Game/ 下的包名，不带扩展名或对象名")
    if registry.is_loading_assets():
        raise RuntimeError("资源注册表尚未加载完")
    seen, edges, issues = set(), {}, []
    todo = deque(roots)
    dirty = set(dirty)
    while todo:
        name = todo.popleft()
        if name in seen:
            continue
        if len(seen) >= limit:
            raise ValueError("依赖链过长，请分组核对")
        seen.add(name)
        assets = registry.get_assets_by_package_name(name, True)
        if not assets:
            issues.append([name, "找不到已保存的包"])
        if name in dirty:
            issues.append([name, "有未保存的改动"])
        if any(part in name.casefold().split("/") for part in ("developers", "xgh_tasks", "tests")):
            issues.append([name, "核对是否引用了试验资源"])
        for asset in assets or []:
            kind = str(asset.asset_class_path.asset_name)
            if kind == "ObjectRedirector":
                issues.append([name, "有重定向器"])
            if kind == "World":
                issues.append([name, "核对当前世界、外部 Actor 和外部对象包"])
        dependencies = registry.get_dependencies(name, options)
        referencers = registry.get_referencers(name, options)
        if dependencies is None or referencers is None:
            issues.append([name, "无法完整获取引用"])
        deps = sorted(map(str, dependencies or []))
        refs = sorted(map(str, referencers or []))
        edges[name] = {"depends": deps, "usedBy": refs}
        if any("/__ExternalActors__/" in p or "/__ExternalObjects__/" in p for p in refs + deps):
            issues.append([name, "涉及外部包"])
        for dep in deps:
            if dep.startswith("/Game/"):
                todo.append(dep)
            elif not dep.startswith(("/Engine/", "/Script/")):
                issues.append([dep, "请检查插件或其他挂载点"])
    return {"packages": edges, "risks": issues,
            "manual": ["核对字符串、配置和运行时动态加载", "核对源件和导入输入", "在干净副本验证加载和重建"]}


def audit(roots):
    import unreal

    registry = unreal.AssetRegistryHelpers.get_asset_registry()
    opts = unreal.AssetRegistryDependencyOptions()
    for field in ("include_soft_package_references", "include_hard_package_references",
                  "include_soft_management_references", "include_hard_management_references"):
        opts.set_editor_property(field, True)
    utility = unreal.EditorLoadingAndSavingUtils
    dirty = list(utility.get_dirty_content_packages()) + list(utility.get_dirty_map_packages())
    return inspect_packages(roots, registry, opts, [pkg.get_path_name() for pkg in dirty])
