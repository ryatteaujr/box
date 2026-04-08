from __future__ import annotations

import ctypes


OCR_NORMAL = 32512
OCR_IBEAM = 32513
OCR_WAIT = 32514
OCR_CROSS = 32515
OCR_UP = 32516
OCR_SIZE = 32640
OCR_ICON = 32641
OCR_SIZENWSE = 32642
OCR_SIZENESW = 32643
OCR_SIZEWE = 32644
OCR_SIZENS = 32645
OCR_SIZEALL = 32646
OCR_NO = 32648
OCR_HAND = 32649
OCR_APPSTARTING = 32650
IDC_CROSS = 32515
IMAGE_CURSOR = 2
LR_SHARED = 0x00008000
SPI_SETCURSORS = 0x0057

REPLACED_CURSOR_IDS = (
    OCR_NORMAL,
    OCR_IBEAM,
    OCR_WAIT,
    OCR_CROSS,
    OCR_UP,
    OCR_SIZE,
    OCR_ICON,
    OCR_SIZENWSE,
    OCR_SIZENESW,
    OCR_SIZEWE,
    OCR_SIZENS,
    OCR_SIZEALL,
    OCR_NO,
    OCR_HAND,
    OCR_APPSTARTING,
)


def set_recording_cursor() -> None:
    """Temporarily replace common Windows cursor shapes with a crosshair."""
    cursor = ctypes.windll.user32.LoadImageW(
        None,
        IDC_CROSS,
        IMAGE_CURSOR,
        0,
        0,
        LR_SHARED,
    )
    if not cursor:
        return

    for cursor_id in REPLACED_CURSOR_IDS:
        copied_cursor = ctypes.windll.user32.CopyImage(cursor, IMAGE_CURSOR, 0, 0, 0)
        if copied_cursor:
            ctypes.windll.user32.SetSystemCursor(copied_cursor, cursor_id)


def restore_cursor() -> None:
    """Reload the user's configured Windows cursor scheme."""
    ctypes.windll.user32.SystemParametersInfoW(SPI_SETCURSORS, 0, None, 0)
