#!/usr/bin/env python3
"""
LuminaSync - PoC Windows 11
Valida: GDI32 gamma ramp (brilho software) + NVIDIA Digital Vibrance (NVAPI via ctypes).

Limitações:
- Gamma: software no monitor primário; não é brilho DDC/backlight; instável com HDR.
- Vibrance: só NVIDIA desktop com DVC no driver; escala inteira min..max (não % da UI).
- Requer Python 64-bit e nvapi64.dll presente no sistema.
- Não altera contraste de hardware.
"""

from __future__ import annotations

import ctypes
import sys
import time
from ctypes import (
    POINTER,
    Structure,
    WinDLL,
    WINFUNCTYPE,
    byref,
    c_int,
    c_long,
    c_uint,
    c_uint32,
    c_ushort,
    c_void_p,
    sizeof,
    wintypes,
)

# --- Constantes NVAPI (vibranceDLL / nvapi.py) ---
NVAPI_OK = 0
NVAPI_END_ENUMERATION = -7
NVAPI_SYSTEM_TYPE_LAPTOP = 1

NVAPI_ID = {
    "Initialize": 0x0150E828,
    "Unload": 0x0D22BDD7E,
    "EnumNvidiaDisplayHandle": 0x9ABDD40D,
    "GetDVCInfo": 0x4085DE45,
    "SetDVCLevel": 0x172409B4,
    "GPU_GetSystemType": 0xBAAABFCC,
}

BRIGHTNESS_FACTOR = 1.10
VIBRANCE_TARGET_RATIO = 0.60
SLEEP_SECONDS = 3


# --- GDI32: GAMMARAMP ---
class GAMMARAMP(Structure):
    _fields_ = [
        ("red", c_ushort * 256),
        ("green", c_ushort * 256),
        ("blue", c_ushort * 256),
    ]


class RECT(Structure):
    _fields_ = [
        ("left", c_long),
        ("top", c_long),
        ("right", c_long),
        ("bottom", c_long),
    ]


class MONITORINFOEXW(Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", RECT),
        ("rcWork", RECT),
        ("dwFlags", wintypes.DWORD),
        ("szDevice", wintypes.WCHAR * 32),
    ]


MONITORINFOF_PRIMARY = 1
_primary_device: str | None = None


def _primary_display_device() -> str:
    """GetDC(NULL) falha em muitos sistemas Win11; usa o nome do monitor primário."""
    global _primary_device
    if _primary_device:
        return _primary_device

    user32 = WinDLL("user32", use_last_error=True)
    found: list[str] = []

    def _callback(hmonitor, _hdc, _rect, _ldata) -> int:
        info = MONITORINFOEXW()
        info.cbSize = sizeof(MONITORINFOEXW)
        if user32.GetMonitorInfoW(hmonitor, byref(info)):
            if info.dwFlags & MONITORINFOF_PRIMARY:
                found.append(info.szDevice)
        return 1

    enum_proc = WINFUNCTYPE(c_int, c_void_p, c_void_p, POINTER(RECT), c_void_p)(_callback)
    user32.EnumDisplayMonitors(None, None, enum_proc, 0)

    _primary_device = found[0] if found else r"\\.\DISPLAY1"
    return _primary_device


def _open_primary_gamma_dc():
    gdi32 = WinDLL("gdi32", use_last_error=True)
    gdi32.CreateDCW.argtypes = [
        wintypes.LPCWSTR,
        wintypes.LPCWSTR,
        wintypes.LPCWSTR,
        c_void_p,
    ]
    gdi32.CreateDCW.restype = wintypes.HDC
    gdi32.DeleteDC.argtypes = [wintypes.HDC]
    gdi32.DeleteDC.restype = wintypes.BOOL

    device = _primary_display_device()
    hdc = gdi32.CreateDCW("DISPLAY", device, None, None)
    if not hdc:
        raise OSError(f"CreateDCW falhou para {device}", ctypes.get_last_error())
    return gdi32, hdc


def _copy_gamma_ramp(src: GAMMARAMP) -> GAMMARAMP:
    dst = GAMMARAMP()
    for ch in ("red", "green", "blue"):
        getattr(dst, ch)[:] = getattr(src, ch)[:]
    return dst


def read_primary_gamma() -> GAMMARAMP:
    gdi32, hdc = _open_primary_gamma_dc()
    gdi32.GetDeviceGammaRamp.argtypes = [wintypes.HDC, ctypes.POINTER(GAMMARAMP)]
    gdi32.GetDeviceGammaRamp.restype = wintypes.BOOL
    try:
        ramp = GAMMARAMP()
        if not gdi32.GetDeviceGammaRamp(hdc, byref(ramp)):
            raise OSError("GetDeviceGammaRamp falhou", ctypes.get_last_error())
        return ramp
    finally:
        gdi32.DeleteDC(hdc)


def apply_primary_gamma(ramp: GAMMARAMP) -> None:
    gdi32, hdc = _open_primary_gamma_dc()
    gdi32.SetDeviceGammaRamp.argtypes = [wintypes.HDC, ctypes.POINTER(GAMMARAMP)]
    gdi32.SetDeviceGammaRamp.restype = wintypes.BOOL
    try:
        if not gdi32.SetDeviceGammaRamp(hdc, byref(ramp)):
            raise OSError("SetDeviceGammaRamp falhou", ctypes.get_last_error())
    finally:
        gdi32.DeleteDC(hdc)


def scale_gamma_brightness(ramp: GAMMARAMP, factor: float) -> GAMMARAMP:
    out = _copy_gamma_ramp(ramp)
    for ch in ("red", "green", "blue"):
        arr = getattr(out, ch)
        for i in range(256):
            arr[i] = min(65535, int(arr[i] * factor))
    return out


def summarize_gamma(ramp: GAMMARAMP) -> str:
    return (
        f"R[0]={ramp.red[0]} R[127]={ramp.red[127]} R[255]={ramp.red[255]} | "
        f"G[255]={ramp.green[255]} B[255]={ramp.blue[255]}"
    )


# --- NVAPI: Digital Vibrance ---
class NV_DISPLAY_DVC_INFO(Structure):
    _fields_ = [
        ("version", c_uint32),
        ("currentLevel", c_int),
        ("minLevel", c_int),
        ("maxLevel", c_int),
    ]


def _nvapi_version() -> int:
    return sizeof(NV_DISPLAY_DVC_INFO) | 0x10000


class NvApiSession:
    """Sessão mínima NVAPI — binding ctypes apenas."""

    def __init__(self) -> None:
        self._dll: WinDLL | None = None
        self._qi = None
        self._fns: dict[str, ctypes._CFuncPtr] = {}

    def _bind(self, name: str, proto) -> None:
        assert self._qi is not None
        ptr = self._qi(NVAPI_ID[name])
        if not ptr:
            raise RuntimeError(f"nvapi_QueryInterface retornou NULL para {name}")
        fn = proto(ptr)
        self._fns[name] = fn

    def open(self) -> None:
        if struct_bits() != 64:
            raise RuntimeError("Esta PoC espera Python 64-bit (nvapi64.dll).")
        for path in ("nvapi64", "nvapi"):
            try:
                self._dll = WinDLL(path)
                break
            except OSError:
                self._dll = None
        if self._dll is None:
            raise RuntimeError("nvapi64.dll não encontrada. Instale driver NVIDIA.")

        self._qi = self._dll.nvapi_QueryInterface
        self._qi.argtypes = [c_uint]
        self._qi.restype = c_void_p

        NVAPI = ctypes.WINFUNCTYPE(c_int)
        self._bind("Initialize", NVAPI)
        self._bind("Unload", NVAPI)

        ENUM = ctypes.WINFUNCTYPE(c_int, c_int, ctypes.POINTER(c_void_p))
        self._bind("EnumNvidiaDisplayHandle", ENUM)

        GET_DVC = ctypes.WINFUNCTYPE(
            c_int, c_void_p, c_uint32, ctypes.POINTER(NV_DISPLAY_DVC_INFO)
        )
        self._bind("GetDVCInfo", GET_DVC)

        SET_DVC = ctypes.WINFUNCTYPE(c_int, c_void_p, c_uint32, c_int)
        self._bind("SetDVCLevel", SET_DVC)

        SYS_TYPE = ctypes.WINFUNCTYPE(c_int, c_void_p, ctypes.POINTER(c_int))
        self._bind("GPU_GetSystemType", SYS_TYPE)

        st = self._fns["Initialize"]()
        if st != NVAPI_OK:
            raise RuntimeError(f"NvAPI_Initialize falhou: {st}")

    def close(self) -> None:
        if "Unload" in self._fns:
            self._fns["Unload"]()

    def primary_display_handle(self) -> int:
        handle = c_void_p()
        st = self._fns["EnumNvidiaDisplayHandle"](0, byref(handle))
        if st == NVAPI_END_ENUMERATION or not handle.value:
            raise RuntimeError("Nenhum display NVIDIA enumerado.")
        if st != NVAPI_OK:
            raise RuntimeError(f"EnumNvidiaDisplayHandle falhou: {st}")
        return handle.value

    def warn_if_laptop(self, gpu_handle: int | None = None) -> None:
        if gpu_handle is None:
            return
        sys_type = c_int()
        st = self._fns["GPU_GetSystemType"](gpu_handle, byref(sys_type))
        if st == NVAPI_OK and sys_type.value == NVAPI_SYSTEM_TYPE_LAPTOP:
            print("[AVISO] GPU tipo laptop: DVC pode não existir no driver.")

    def get_dvc(self, display: int) -> NV_DISPLAY_DVC_INFO:
        info = NV_DISPLAY_DVC_INFO()
        info.version = _nvapi_version()
        st = self._fns["GetDVCInfo"](display, 0, byref(info))
        if st != NVAPI_OK:
            raise RuntimeError(f"NvAPI_GetDVCInfo falhou: {st}")
        return info

    def set_dvc(self, display: int, level: int) -> None:
        st = self._fns["SetDVCLevel"](display, 0, int(level))
        if st != NVAPI_OK:
            raise RuntimeError(f"NvAPI_SetDVCLevel({level}) falhou: {st}")


def struct_bits() -> int:
    return 64 if sys.maxsize > 2**32 else 32


def vibrance_level_for_ratio(info: NV_DISPLAY_DVC_INFO, ratio: float) -> int:
    span = info.maxLevel - info.minLevel
    return min(info.maxLevel, info.minLevel + int(round(span * ratio)))


def main() -> int:
    print("=== LuminaSync PoC ===\n")
    print(f"[Gamma] Monitor primário: {_primary_display_device()}\n")

    original_gamma: GAMMARAMP | None = None
    try:
        original_gamma = read_primary_gamma()
        print("[Gamma] Estado atual:", summarize_gamma(original_gamma))

        boosted = scale_gamma_brightness(original_gamma, BRIGHTNESS_FACTOR)
        print(f"[Gamma] Aplicando fator {BRIGHTNESS_FACTOR} ...")
        apply_primary_gamma(boosted)
        print("[Gamma] Após alteração:", summarize_gamma(boosted))
    except OSError as e:
        print(f"[Gamma] ERRO: {e}")
        return 1

    nv: NvApiSession | None = None
    display = 0
    original_level: int | None = None
    nv_ok = False

    try:
        nv = NvApiSession()
        nv.open()
        display = nv.primary_display_handle()
        info = nv.get_dvc(display)
        original_level = info.currentLevel
        test_level = vibrance_level_for_ratio(info, VIBRANCE_TARGET_RATIO)
        nv_ok = True

        print(
            f"[Vibrance] atual={info.currentLevel} min={info.minLevel} "
            f"max={info.maxLevel} -> teste={test_level} (~{VIBRANCE_TARGET_RATIO:.0%} da escala)"
        )
        nv.set_dvc(display, test_level)
        print("[Vibrance] Nível de teste aplicado.")
    except Exception as e:
        print(f"[Vibrance] ERRO (gamma ainda ativo): {e}")

    print(f"\nAguardando {SLEEP_SECONDS}s (observe a tela)...\n")
    time.sleep(SLEEP_SECONDS)

    print("=== Restaurando valores originais ===")
    if original_gamma is not None:
        try:
            apply_primary_gamma(original_gamma)
            print("[Gamma] Restaurado:", summarize_gamma(original_gamma))
        except OSError as e:
            print(f"[Gamma] FALHA ao restaurar: {e}")
            return 2

    if nv_ok and nv is not None and original_level is not None:
        try:
            nv.set_dvc(display, original_level)
            check = nv.get_dvc(display)
            print(f"[Vibrance] Restaurado para {original_level} (lido: {check.currentLevel})")
        except Exception as e:
            print(f"[Vibrance] FALHA ao restaurar: {e}")
            return 3

    try:
        if nv is not None:
            nv.close()
    except Exception:
        pass

    print("\nPoC concluída.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
