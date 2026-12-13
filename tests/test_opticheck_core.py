"""Pruebas unitarias para el motor de recomendaciones, utilidades y respaldos."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from opticheck.actions.backup import list_backups
from opticheck.core.recommender import generate_recommendations
from opticheck.core.scanner import _evaluate_hardware_capability
from opticheck.models import (
    AmdAdrenalinInfo,
    ClearTypeInfo,
    CpuInfo,
    DisplayInfo,
    DpiOverrideInfo,
    FontCacheInfo,
    GpuInfo,
    PartitionInfo,
    Priority,
    RamInfo,
    ServiceStatusInfo,
    StorageDriveInfo,
    StorageInfo,
    SystemScanReport,
    WindowsSystemInfo,
)
from opticheck.utils.subprocess_runner import decode_windows_bytes


class TestOptiCheckCore(unittest.TestCase):
    def _build_capable_report(self) -> SystemScanReport:
        report = SystemScanReport(
            windows=WindowsSystemInfo(
                edition="Windows 11 Pro",
                display_version="24H2",
                build_number=26100,
                temp_reclaimable_mb=50.0,
                thumbcache_reclaimable_mb=10.0,
            ),
            cpu=CpuInfo(
                name="AMD Ryzen 9 7900X 12-Core Processor",
                physical_cores=12,
                logical_threads=24,
                power_plan_name="Equilibrado",
            ),
            ram=RamInfo(
                total_gb=32.0,
                module_count=2,
                configured_speed_mhz=6000,
                rated_speed_mhz=6000,
                memory_type="DDR5",
            ),
            storage=StorageInfo(
                physical_drives=[
                    StorageDriveInfo("Samsung 990 PRO", "NVMe", "NVMe", 1000.0, "Saludable")
                ],
                partitions=[PartitionInfo("C:\\", "OS", "NTFS", 930.0, 450.0, 51.6)],
                has_nvme_or_ssd=True,
            ),
            gpus=[
                GpuInfo("AMD Radeon RX 9070 XT", "AMD", "32.0.1", "2026-01-01", 16384, "PCI\\VEN_1002", True)
            ],
            displays=[
                DisplayInfo(
                    device_name=r"\\.\DISPLAY1",
                    friendly_name="Monitor Principal",
                    is_primary=True,
                    active_width=2560,
                    active_height=1440,
                    native_width=2560,
                    native_height=1440,
                    refresh_rate_hz=240.0,
                    max_supported_hz=240.0,
                    bits_per_color_channel=10,
                    color_encoding="RGB",
                    dpi_percent=100,
                )
            ],
            amd_info=AmdAdrenalinInfo(
                amd_gpu_detected=True,
                manual_checks=["Verificar RGB 4:4:4 Completo en Adrenalin"],
            ),
            cleartype=ClearTypeInfo(
                font_smoothing_reg="2",
                font_smoothing_live=True,
                font_smoothing_type=2,
                font_smoothing_gamma=1200,
                font_smoothing_orientation=1,
                visual_fx_setting=0,
            ),
            font_cache=FontCacheInfo(service_state="Running", service_start_type="Auto", cache_size_mb=12.0),
        )
        _evaluate_hardware_capability(report)
        return report

    def test_capable_hardware_profile_detected(self) -> None:
        report = self._build_capable_report()
        self.assertTrue(report.capable_hardware_profile)
        recs = generate_recommendations(report)
        ids = {r.id for r in recs}
        self.assertIn("info_capable_hardware", ids)
        self.assertIn("info_amd_adrenalin_guide", ids)
        self.assertNotIn("fix_cleartype_sharpness", ids)

    def test_cleartype_and_dpi_overrides_flagged_high(self) -> None:
        report = self._build_capable_report()
        report.cleartype.font_smoothing_type = 1
        report.cleartype.visual_fx_setting = 2
        report.cleartype.issues = ["FontSmoothingType != 2", "VisualFXSetting=2"]
        report.displays[0].dpi_percent = 125
        report.dpi_overrides = [
            DpiOverrideInfo(
                app_path=r"C:\Users\User\AppData\Local\Discord\app-1.0\Discord.exe",
                app_name="Discord.exe",
                scope="HKCU",
                flags="~ DPIUNAWARE",
                is_problematic=True,
                note="DPIUNAWARE causa borrosidad",
            )
        ]

        recs = generate_recommendations(report)
        by_id = {r.id: r for r in recs}
        self.assertIn("fix_cleartype_sharpness", by_id)
        self.assertEqual(by_id["fix_cleartype_sharpness"].priority, Priority.ALTA)
        self.assertTrue(by_id["fix_cleartype_sharpness"].default_selected)

        self.assertIn("fix_dpi_overrides", by_id)
        self.assertEqual(by_id["fix_dpi_overrides"].priority, Priority.ALTA)
        self.assertIn("Discord.exe", by_id["fix_dpi_overrides"].title)

    def test_ycbcr_and_non_native_and_ram_xmp_recommendations(self) -> None:
        report = self._build_capable_report()
        report.displays[0].color_encoding = "YCbCr 4:2:2"
        report.displays[0].active_width = 1920
        report.displays[0].active_height = 1080
        report.displays[0].refresh_rate_hz = 60.0
        report.ram.below_expected_xmp = True
        report.ram.configured_speed_mhz = 4800
        report.ram.xmp_note = "DDR5 en base 4800 MHz"

        recs = generate_recommendations(report)
        ids = {r.id for r in recs}
        self.assertTrue(any(i.startswith("display_chroma_") for i in ids))
        self.assertTrue(any(i.startswith("display_non_native_") for i in ids))
        self.assertTrue(any(i.startswith("display_refresh_rate_") for i in ids))
        self.assertIn("info_ram_xmp", ids)

    def test_fontcache_not_duplicated_in_services(self) -> None:
        report = self._build_capable_report()
        report.font_cache.has_issue = True
        report.font_cache.note = "FontCache deshabilitado"
        report.services = [
            ServiceStatusInfo("FontCache", "FontCache", "Disabled", "Stopped", "Auto", True, "Impacto fuentes"),
        ]
        recs = generate_recommendations(report)
        ids = {r.id for r in recs}
        self.assertIn("fix_font_cache", ids)
        self.assertNotIn("restore_essential_services", ids)

    def test_decode_utf16le_sfc_output(self) -> None:
        sample = "Iniciando examen en el sistema.\r\n".encode("utf-16-le")
        self.assertEqual(decode_windows_bytes(sample).strip(), "Iniciando examen en el sistema.")

    def test_third_party_power_plan_is_optional_automated(self) -> None:
        report = self._build_capable_report()
        report.cpu.power_plan_name = "QuickCpuScheme"
        report.cpu.power_plan_guid = "8d4cd81c-48fa-43e5-ac67-a0832c2e1634"
        recs = generate_recommendations(report)
        by_id = {r.id: r for r in recs}
        self.assertIn("fix_power_plan_third_party", by_id)
        self.assertTrue(by_id["fix_power_plan_third_party"].is_automated)
        self.assertFalse(by_id["fix_power_plan_third_party"].default_selected)

    def test_list_backups_reads_reg_and_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            reg_f = tmp_path / "backup_20261212_100000.reg"
            reg_f.write_text("Windows Registry Editor Version 5.00\r\n", encoding="utf-16")
            json_f = tmp_path / "backup_20261212_100000.json"
            json_f.write_text(
                '{"id": "backup_20261212_100000", "timestamp": "2026-12-12 10:00:00", '
                '"description": "Prueba", "actions": ["ClearType"], "restore_point_created": true}',
                encoding="utf-8",
            )
            with patch("opticheck.actions.backup.get_backups_dir", return_value=tmp_path):
                records = list_backups()
                self.assertEqual(len(records), 1)
                self.assertEqual(records[0].description, "Prueba")
                self.assertTrue(records[0].restore_point_created)


if __name__ == "__main__":
    unittest.main()

