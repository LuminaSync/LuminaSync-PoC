#!/usr/bin/env python3
"""
LuminaSync - Teste dos parâmetros do Painel NVIDIA (Ajustar configurações de cor).

Parâmetros do painel (exemplo do usuário):
  Brilho +42%, Contraste +50%, Gama +0.92, Vibrance +50%, Matiz +0°

Métodos testados:
  - Brilho / Contraste / Gama: rampa GDI32 (mesmo caminho que o Painel NVIDIA usa)
    via algoritmo CalculateLUT (NvAPIWrapper #20 / falahati).
  - Digital Vibrance / Matiz: NVAPI GetDVCInfo/SetDVCLevel, GetHUEInfo/SetHUEAngle.

Fluxo: ler estado -> aplicar valores-alvo -> aguardar -> restaurar.
"""

from __future__ import annotations

import sys
import time
import winreg
from dataclasses import dataclass

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from poc_test import (
    GAMMARAMP,
    NV_DISPLAY_DVC_INFO,
    NvApiSession,
    _copy_gamma_ramp,
    _primary_display_device,
    apply_primary_gamma,
    read_primary_gamma,
    summarize_gamma,
    vibrance_level_for_ratio,
)

SLEEP_SECONDS = 5

# Valores exibidos no Painel NVIDIA (captura do usuário)
PANEL_BRIGHTNESS_PCT = 42.0   # +42%
PANEL_CONTRAST_PCT = 50.0     # +50%
PANEL_GAMMA = 0.92            # +0.92 (valor absoluto da gama, não %)
PANEL_VIBRANCE_PCT = 50.0     # +50%
PANEL_HUE_DEG = 0             # +0°

# IDs de registry (NVTweak / nvBrightness) — somente leitura para correlação
REG_COLOR_IDS = {
    3538946: "BrightnessRed",
    3538947: "BrightnessGreen",
    3538948: "BrightnessBlue",
    3538949: "ContrastRed",
    3538950: "ContrastGreen",
    3538951: "ContrastBlue",
    3538952: "GammaRed",
    3538953: "GammaGreen",
    3538954: "GammaBlue",
}


@dataclass
class PanelColorState:
    gamma_ramp: GAMMARAMP
    vibrance_level: int | None
    vibrance_min: int | None
    vibrance_max: int | None
    hue_angle: int | None
    registry: dict[str, int]


# --- NVAPI Hue (mesmo padrão DVC) ---
from ctypes import Structure, c_int, c_uint32, byref, sizeof
import ctypes

NVAPI_OK = 0

NVAPI_ID_HUE = {
    "GetHUEInfo": 0x95B64341,
    "SetHUEAngle": 0xF5A0F22C,
}


class NV_DISPLAY_HUE_INFO(Structure):
    _fields_ = [
        ("version", c_uint32),
        ("currentAngle", c_int),
        ("defaultAngle", c_int),
    ]


def _hue_version() -> int:
    return sizeof(NV_DISPLAY_HUE_INFO) | 0x10000


class NvApiColorSession(NvApiSession):
    """Estende a sessão PoC com matiz (Hue)."""

    def open(self) -> None:
        super().open()
        GET_HUE = ctypes.WINFUNCTYPE(
            c_int, ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(NV_DISPLAY_HUE_INFO)
        )
        SET_HUE = ctypes.WINFUNCTYPE(c_int, ctypes.c_void_p, ctypes.c_uint32, c_int)
        self._bind_extra("GetHUEInfo", NVAPI_ID_HUE["GetHUEInfo"], GET_HUE)
        self._bind_extra("SetHUEAngle", NVAPI_ID_HUE["SetHUEAngle"], SET_HUE)

    def _bind_extra(self, name: str, api_id: int, proto) -> None:
        assert self._qi is not None
        ptr = self._qi(api_id)
        if not ptr:
            raise RuntimeError(f"nvapi_QueryInterface NULL: {name}")
        self._fns[name] = proto(ptr)

    def get_hue(self, display: int) -> NV_DISPLAY_HUE_INFO:
        info = NV_DISPLAY_HUE_INFO()
        info.version = _hue_version()
        st = self._fns["GetHUEInfo"](display, 0, byref(info))
        if st != NVAPI_OK:
            raise RuntimeError(f"NvAPI_GetHUEInfo falhou: {st}")
        return info

    def set_hue(self, display: int, angle: int) -> None:
        st = self._fns["SetHUEAngle"](display, 0, int(angle) % 360)
        if st != NVAPI_OK:
            raise RuntimeError(f"NvAPI_SetHUEAngle({angle}) falhou: {st}")


def calculate_lut_channel(
    brightness: float = 0.5,
    contrast: float = 0.5,
    gamma: float = 1.0,
) -> list[int]:
    """
    LUT 256 pontos — port do NvAPIWrapper issue #20 (falahati).
    brightness/contrast: 0.0–1.0, 0.5 = neutro (como no Painel NVIDIA).
    gamma: expoente 0.4–2.8 (valor absoluto do slider de gama).
    """
    data_points = 256
    gamma = max(0.4, min(2.8, gamma))
    contrast = (max(0.0, min(1.0, contrast)) - 0.5) * 2.0
    brightness = (max(0.0, min(1.0, brightness)) - 0.5) * 2.0

    offset = contrast * -25.4 if contrast > 0 else contrast * -32.0
    range_val = (data_points - 1) + offset * 2.0
    offset += brightness * (range_val / 5.0)

    result: list[int] = []
    for i in range(data_points):
        factor = (i + offset) / range_val
        factor = factor ** (1.0 / gamma)
        factor = max(0.0, min(1.0, factor))
        result.append(int(round(factor * 65535)))
    return result


def panel_percent_to_slider(percent_offset: float) -> float:
    """Converte '+42%' do painel para entrada 0–1 (50% interno = neutro)."""
    return max(0.0, min(1.0, 0.5 + percent_offset / 100.0))


def build_gamma_ramp(brightness_pct: float, contrast_pct: float, gamma_val: float) -> GAMMARAMP:
    b = panel_percent_to_slider(brightness_pct)
    c = panel_percent_to_slider(contrast_pct)
    lut = calculate_lut_channel(b, c, gamma_val)
    ramp = GAMMARAMP()
    for i in range(256):
        ramp.red[i] = lut[i]
        ramp.green[i] = lut[i]
        ramp.blue[i] = lut[i]
    return ramp


def read_nvidia_color_registry() -> dict[str, int]:
    base = r"Software\NVIDIA Corporation\Global\NVTweak\Devices"
    out: dict[str, int] = {}
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, base) as devices:
            i = 0
            while True:
                try:
                    sub = winreg.EnumKey(devices, i)
                except OSError:
                    break
                i += 1
                try:
                    with winreg.OpenKey(devices, f"{sub}\\Color") as color_key:
                        for reg_id, name in REG_COLOR_IDS.items():
                            try:
                                val, _ = winreg.QueryValueEx(color_key, str(reg_id))
                                out[name] = int(val)
                            except OSError:
                                pass
                except OSError:
                    continue
                if out:
                    break
    except OSError:
        pass
    return out


def read_state(nv: NvApiColorSession | None, display: int) -> PanelColorState:
    ramp = read_primary_gamma()
    v_level = v_min = v_max = hue = None
    if nv is not None:
        try:
            dvc = nv.get_dvc(display)
            v_level, v_min, v_max = dvc.currentLevel, dvc.minLevel, dvc.maxLevel
        except Exception:
            pass
        try:
            hue = nv.get_hue(display).currentAngle
        except Exception:
            pass
    return PanelColorState(
        gamma_ramp=ramp,
        vibrance_level=v_level,
        vibrance_min=v_min,
        vibrance_max=v_max,
        hue_angle=hue,
        registry=read_nvidia_color_registry(),
    )


def print_state(label: str, state: PanelColorState) -> None:
    print(f"\n--- {label} ---")
    print(f"  Monitor GDI: {_primary_display_device()}")
    print(f"  Rampa GDI:   {summarize_gamma(state.gamma_ramp)}")
    if state.vibrance_level is not None:
        print(
            f"  Vibrance:    {state.vibrance_level} "
            f"(min={state.vibrance_min}, max={state.vibrance_max})"
        )
    if state.hue_angle is not None:
        print(f"  Matiz:       {state.hue_angle}°")
    if state.registry:
        print("  Registry NVIDIA (NVTweak/Color):")
        for name, val in sorted(state.registry.items()):
            print(f"    {name}: {val} (0x{val:X})")


def vibrance_from_panel_percent(info: NV_DISPLAY_DVC_INFO, percent: float) -> int:
    """'+50%' no Painel ≈ 50% da faixa 0–63 → nível ~32."""
    ratio = max(0.0, min(100.0, percent)) / 100.0
    span = info.maxLevel - info.minLevel
    return min(info.maxLevel, info.minLevel + int(round(span * ratio)))


def registry_to_lut_inputs(reg: dict[str, int]) -> tuple[float, float, float]:
    """
    Converte valores NVTweak (escala ~100 = neutro, gama em centésimos).
    Correlaciona com o registry lido neste PC: Gamma=92 -> 0.92, etc.
    """
    brightness = reg.get("BrightnessRed", 100) / 100.0
    contrast = reg.get("ContrastRed", 100) / 100.0
    gamma = reg.get("GammaRed", 100) / 100.0
    return brightness, contrast, gamma


def main() -> int:
    print("=== LuminaSync — Teste Painel NVIDIA (cor da área de trabalho) ===\n")
    print("Alvo do teste (valores do seu Painel NVIDIA):")
    print(f"  Brilho +{PANEL_BRIGHTNESS_PCT:.0f}%  Contraste +{PANEL_CONTRAST_PCT:.0f}%  "
          f"Gama {PANEL_GAMMA}  Vibrance +{PANEL_VIBRANCE_PCT:.0f}%  Matiz {PANEL_HUE_DEG}°\n")

    nv: NvApiColorSession | None = None
    display = 0
    original: PanelColorState | None = None
    results: dict[str, str] = {}

    try:
        nv = NvApiColorSession()
        nv.open()
        display = nv.primary_display_handle()
    except Exception as e:
        print(f"[AVISO] NVAPI indisponível: {e}")
        nv = None

    try:
        original = read_state(nv, display)
        print_state("Estado ANTES", original)

        # --- Aplicar parâmetros do painel ---
        target_ramp = build_gamma_ramp(
            PANEL_BRIGHTNESS_PCT, PANEL_CONTRAST_PCT, PANEL_GAMMA
        )
        b_in = panel_percent_to_slider(PANEL_BRIGHTNESS_PCT)
        c_in = panel_percent_to_slider(PANEL_CONTRAST_PCT)
        print(
            f"\n[Aplicar] GDI LUT: brilho_entrada={b_in:.2f} "
            f"contraste_entrada={c_in:.2f} gama={PANEL_GAMMA}"
        )
        try:
            apply_primary_gamma(target_ramp)
            results["Brilho/Contraste/Gama (GDI32)"] = "OK — rampa aplicada"
        except OSError as e:
            results["Brilho/Contraste/Gama (GDI32)"] = f"FALHA: {e}"

        if nv is not None:
            try:
                dvc = nv.get_dvc(display)
                v_target = vibrance_from_panel_percent(dvc, PANEL_VIBRANCE_PCT)
                nv.set_dvc(display, v_target)
                results["Digital Vibrance (NVAPI)"] = (
                    f"OK — nível {v_target} (~+{PANEL_VIBRANCE_PCT:.0f}% na escala)"
                )
            except Exception as e:
                results["Digital Vibrance (NVAPI)"] = f"FALHA: {e}"

            try:
                nv.set_hue(display, PANEL_HUE_DEG)
                check = nv.get_hue(display)
                results["Matiz (NVAPI)"] = (
                    f"OK — {PANEL_HUE_DEG}° (lido: {check.currentAngle}°)"
                )
            except Exception as e:
                results["Matiz (NVAPI)"] = f"FALHA: {e}"

        if original and original.registry:
            rb, rc, rg = registry_to_lut_inputs(original.registry)
            print(
                f"\n[Referência] LUT a partir do registry NVIDIA: "
                f"brilho={rb:.2f} contraste={rc:.2f} gama={rg:.2f}"
            )
            reg_ramp = build_gamma_ramp(
                (rb - 0.5) * 100.0,
                (rc - 0.5) * 100.0,
                rg,
            )
            print(f"  Rampa registry: {summarize_gamma(reg_ramp)}")

        after_apply = read_state(nv, display)
        print_state("Estado APÓS aplicar (leitura API)", after_apply)

        print(f"\n>>> Observe o Painel NVIDIA e a tela por {SLEEP_SECONDS}s <<<\n")
        time.sleep(SLEEP_SECONDS)

        # --- Restaurar ---
        print("=== Restaurando estado original ===")
        if original is not None:
            try:
                apply_primary_gamma(original.gamma_ramp)
            except OSError as e:
                print(f"[GDI] Falha ao restaurar rampa: {e}")
                return 2
            if nv is not None and original.vibrance_level is not None:
                try:
                    nv.set_dvc(display, original.vibrance_level)
                except Exception as e:
                    print(f"[Vibrance] Falha ao restaurar: {e}")
                    return 3
            if nv is not None and original.hue_angle is not None:
                try:
                    nv.set_hue(display, original.hue_angle)
                except Exception as e:
                    print(f"[Matiz] Falha ao restaurar: {e}")
                    return 4

        restored = read_state(nv, display)
        print_state("Estado RESTAURADO", restored)

    finally:
        if nv is not None:
            try:
                nv.close()
            except Exception:
                pass

    print("\n=== Resumo do teste ===")
    for param, status in results.items():
        print(f"  {param}: {status}")

    print(
        "\nNotas:\n"
        "  - Brilho/Contraste/Gama do painel usam rampa GDI32 (não há NVAPI pública).\n"
        "  - Compare visualmente se a tela ficou próxima dos sliders do Painel NVIDIA.\n"
        "  - Registry NVTweak guarda cópia dos valores; alterar só via GDI não atualiza o painel.\n"
        "  - Vibrance/Matiz são driver NVIDIA (NVAPI); devem refletir no Painel após aplicar."
    )
    failed = sum(1 for s in results.values() if s.startswith("FALHA"))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
