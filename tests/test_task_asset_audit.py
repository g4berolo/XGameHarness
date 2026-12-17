import runpy
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

inspect = runpy.run_path(str(Path(__file__).resolve().parents[1] /
                              "plugins/unreal-pack/scripts/task_asset_audit.py"))["inspect_packages"]


class TestAudit(unittest.TestCase):
    def test_unreal_registry(self):
        registry = Mock()
        registry.is_loading_assets.return_value = False
        deps = {"/Game/Map": ["/Game/Developers/T", "/Game/Texture"],
                "/Game/Developers/T": ["/Game/Map"], "/Game/Texture": []}
        registry.get_dependencies.side_effect = lambda name, options: deps[name]
        registry.get_referencers.return_value = ["/Game/__ExternalActors__/Map/A"]
        registry.get_assets_by_package_name.side_effect = lambda name, disk: (
            [] if name == "/Game/Texture" else [SimpleNamespace(asset_class_path=SimpleNamespace(
                asset_name="World" if name == "/Game/Map" else "ObjectRedirector"))])
        report = inspect(["/Game/Map"], registry, object(), ["/Game/Map"])
        self.assertEqual(set(report["packages"]), set(deps))
        risks = str(report["risks"])
        for marker in ("未保存", "外部", "试验", "重定向", "找不到"):
            self.assertIn(marker, risks)
        registry.is_loading_assets.return_value = True
        with self.assertRaises(RuntimeError):
            inspect(["/Game/Map"], registry, object())
