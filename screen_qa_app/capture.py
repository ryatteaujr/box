from __future__ import annotations

import ctypes
from ctypes import wintypes
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageDraw, ImageGrab

from config import MAX_IMAGE_DIMENSION, SCREENSHOTS_DIR
from dpi import set_process_dpi_awareness


@dataclass
class PointerMetadata:
    original_width: int
    original_height: int
    mouse_x: int
    mouse_y: int
    normalized_x: float
    normalized_y: float
    sent_width: int
    sent_height: int
    sent_mouse_x: int
    sent_mouse_y: int
    virtual_screen_left: int
    virtual_screen_top: int
    virtual_screen_width: int
    virtual_screen_height: int
    absolute_screen_x: int
    absolute_screen_y: int
    active_window_title: str
    active_process_name: str
    active_process_path: str
    pointer_window_title: str
    pointer_process_name: str
    pointer_process_path: str

    def to_dict(self) -> dict:
        return asdict(self)

    def to_prompt_text(self) -> str:
        return (
            "Pointer metadata:\n"
            f"- Original screenshot size: {self.original_width}x{self.original_height}\n"
            f"- Mouse position in original image: ({self.mouse_x}, {self.mouse_y})\n"
            f"- Normalized mouse position: ({self.normalized_x:.4f}, {self.normalized_y:.4f})\n"
            f"- Sent image size: {self.sent_width}x{self.sent_height}\n"
            f"- Mouse position in sent image: ({self.sent_mouse_x}, {self.sent_mouse_y})\n"
            f"- Virtual desktop origin: ({self.virtual_screen_left}, {self.virtual_screen_top})\n"
            f"- Virtual desktop size: {self.virtual_screen_width}x{self.virtual_screen_height}\n"
            f"- Absolute screen mouse position: ({self.absolute_screen_x}, {self.absolute_screen_y})\n"
            f"- Active window title: {self.active_window_title or 'unknown'}\n"
            f"- Active process: {self.active_process_name or 'unknown'}\n"
            f"- Active process path: {self.active_process_path or 'unknown'}\n"
            f"- Window under mouse title: {self.pointer_window_title or 'unknown'}\n"
            f"- Process under mouse: {self.pointer_process_name or 'unknown'}\n"
            f"- Process under mouse path: {self.pointer_process_path or 'unknown'}"
        )


@dataclass
class ScreenshotCapture:
    annotated_path: Path
    metadata: PointerMetadata


class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


PROCESS_QUERY_LIMITED_INFORMATION = 0x1000


def _get_cursor_position() -> tuple[int, int]:
    point = POINT()
    if not ctypes.windll.user32.GetCursorPos(ctypes.byref(point)):
        raise RuntimeError("Could not read the current mouse pointer position.")
    return point.x, point.y


def _get_window_title(hwnd: int) -> str:
    if not hwnd:
        return ""
    length = ctypes.windll.user32.GetWindowTextLengthW(hwnd)
    if length <= 0:
        return ""
    buffer = ctypes.create_unicode_buffer(length + 1)
    ctypes.windll.user32.GetWindowTextW(hwnd, buffer, length + 1)
    return buffer.value


def _get_window_process_path(hwnd: int) -> str:
    if not hwnd:
        return ""

    process_id = wintypes.DWORD()
    ctypes.windll.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(process_id))
    if not process_id.value:
        return ""

    handle = ctypes.windll.kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, process_id.value)
    if not handle:
        return ""

    try:
        size = wintypes.DWORD(32768)
        buffer = ctypes.create_unicode_buffer(size.value)
        ok = ctypes.windll.kernel32.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size))
        return buffer.value if ok else ""
    finally:
        ctypes.windll.kernel32.CloseHandle(handle)


def _get_window_info(hwnd: int) -> dict[str, str]:
    process_path = _get_window_process_path(hwnd)
    return {
        "title": _get_window_title(hwnd),
        "process_path": process_path,
        "process_name": Path(process_path).name if process_path else "",
    }


def _get_window_under_pointer(screen_x: int, screen_y: int) -> int:
    point = POINT(screen_x, screen_y)
    return ctypes.windll.user32.WindowFromPoint(point)


def _get_virtual_screen_bounds() -> tuple[int, int, int, int]:
    user32 = ctypes.windll.user32
    return (
        user32.GetSystemMetrics(76),
        user32.GetSystemMetrics(77),
        user32.GetSystemMetrics(78),
        user32.GetSystemMetrics(79),
    )


def _resize_for_upload(image: Image.Image) -> Image.Image:
    max_side = max(image.size)
    if max_side <= MAX_IMAGE_DIMENSION:
        return image.copy()

    scale = MAX_IMAGE_DIMENSION / max_side
    new_size = (max(1, int(image.width * scale)), max(1, int(image.height * scale)))
    return image.resize(new_size, Image.Resampling.LANCZOS)


def draw_pointer_marker(image: Image.Image, x: int, y: int) -> None:
    """Draw a small crosshair and offset hollow circle without covering the target."""
    draw = ImageDraw.Draw(image)
    red = (235, 35, 35)
    white = (255, 255, 255)

    crosshair_radius = 10
    gap = 3
    line_width = 3
    draw.line((x - crosshair_radius, y, x - gap, y), fill=white, width=line_width + 2)
    draw.line((x + gap, y, x + crosshair_radius, y), fill=white, width=line_width + 2)
    draw.line((x, y - crosshair_radius, x, y - gap), fill=white, width=line_width + 2)
    draw.line((x, y + gap, x, y + crosshair_radius), fill=white, width=line_width + 2)
    draw.line((x - crosshair_radius, y, x - gap, y), fill=red, width=line_width)
    draw.line((x + gap, y, x + crosshair_radius, y), fill=red, width=line_width)
    draw.line((x, y - crosshair_radius, x, y - gap), fill=red, width=line_width)
    draw.line((x, y + gap, x, y + crosshair_radius), fill=red, width=line_width)

    circle_radius = 22
    bbox = (
        x - circle_radius,
        y - circle_radius,
        x + circle_radius,
        y + circle_radius,
    )
    draw.ellipse(bbox, outline=white, width=6)
    draw.ellipse(bbox, outline=red, width=4)


def capture_annotated_screenshot() -> ScreenshotCapture:
    set_process_dpi_awareness()
    SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)

    screen_x, screen_y = _get_cursor_position()
    origin_x, origin_y, virtual_width, virtual_height = _get_virtual_screen_bounds()
    active_window = _get_window_info(ctypes.windll.user32.GetForegroundWindow())
    pointer_window = _get_window_info(_get_window_under_pointer(screen_x, screen_y))
    original = ImageGrab.grab(all_screens=True)
    mouse_x = max(0, min(original.width - 1, screen_x - origin_x))
    mouse_y = max(0, min(original.height - 1, screen_y - origin_y))

    sent = _resize_for_upload(original)
    scale_x = sent.width / original.width
    scale_y = sent.height / original.height
    sent_mouse_x = max(0, min(sent.width - 1, int(mouse_x * scale_x)))
    sent_mouse_y = max(0, min(sent.height - 1, int(mouse_y * scale_y)))
    draw_pointer_marker(sent, sent_mouse_x, sent_mouse_y)

    metadata = PointerMetadata(
        original_width=original.width,
        original_height=original.height,
        mouse_x=mouse_x,
        mouse_y=mouse_y,
        normalized_x=mouse_x / original.width,
        normalized_y=mouse_y / original.height,
        sent_width=sent.width,
        sent_height=sent.height,
        sent_mouse_x=sent_mouse_x,
        sent_mouse_y=sent_mouse_y,
        virtual_screen_left=origin_x,
        virtual_screen_top=origin_y,
        virtual_screen_width=virtual_width,
        virtual_screen_height=virtual_height,
        absolute_screen_x=screen_x,
        absolute_screen_y=screen_y,
        active_window_title=active_window["title"],
        active_process_name=active_window["process_name"],
        active_process_path=active_window["process_path"],
        pointer_window_title=pointer_window["title"],
        pointer_process_name=pointer_window["process_name"],
        pointer_process_path=pointer_window["process_path"],
    )

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    annotated_path = SCREENSHOTS_DIR / f"screen_{timestamp}.png"
    sent.save(annotated_path)
    return ScreenshotCapture(annotated_path=annotated_path, metadata=metadata)
