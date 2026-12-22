"""Windows shell and GUI integration, imported only on Windows."""
import ctypes
import os
from pathlib import Path
import sys


def desktop():
    # CSIDL_DESKTOPDIRECTORY follows the user's redirection (including OneDrive).
    path = ctypes.create_unicode_buffer(32768)
    try:
        if ctypes.windll.shell32.SHGetFolderPathW(None, 0x10, None, 0, path) == 0 and path.value:
            return path.value
    except (AttributeError, OSError):
        pass
    return os.path.expanduser('~/Desktop')


def prepare_tk(app_id):
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(app_id)
    except (AttributeError, OSError):
        pass
    # Must precede tkinter/TkDND initialization, including source launches.
    user32 = ctypes.windll.user32
    try:
        if user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4)):  # Per-monitor V2
            return
    except AttributeError:
        pass
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except (AttributeError, OSError):
        user32.SetProcessDPIAware()


def display_metrics(root):
    """Return DPI factor and the usable client area in device pixels."""
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    hwnd = wintypes.HWND(root.winfo_id())
    try:
        dpi = user32.GetDpiForWindow(hwnd) or 96
    except AttributeError:
        dpi = root.winfo_fpixels('1i')
    work = wintypes.RECT()
    if user32.SystemParametersInfoW(0x30, 0, ctypes.byref(work), 0):
        width, height = work.right - work.left, work.bottom - work.top
    else:
        width, height = root.winfo_screenwidth(), root.winfo_screenheight()
    ratio = dpi / 96
    return ratio, width - round(40 * ratio), height - round(64 * ratio)


def style_window(root):
    assets = Path(getattr(sys, '_MEIPASS', Path(__file__).parent)) / 'assets'
    icon = assets / 'app.ico'
    if icon.is_file():
        root.iconbitmap(default=str(icon))
    else:
        from PIL import Image, ImageTk
        with Image.open(assets / 'app_icon_source.png') as src:
            root._win_icon = ImageTk.PhotoImage(src.resize((64, 64), Image.Resampling.LANCZOS))
        root.iconphoto(True, root._win_icon)


def draw_symbol(canvas, kind, x, y, width, height, *colors):
    """Render small curved icons at 4x, then downsample to their final pixel size."""
    from PIL import Image, ImageDraw, ImageTk
    factor = 4
    w, h = width * factor, height * factor
    image = Image.new('RGBA', (w, h))
    pen = ImageDraw.Draw(image)
    if kind == 'folder':
        light, mid, front, shine = colors
        r = round(w * .065)
        pen.rounded_rectangle((0, .06*h, .45*w, .45*h), r, fill=light)
        pen.rounded_rectangle((0, .2*h, w-1, .85*h), r, fill=mid)
        pen.rounded_rectangle((0, .44*h, w-1, .98*h), r, fill=front)
        pen.line((.09*w, .5*h, .91*w, .5*h), fill=shine, width=max(2, round(.03*h)))
    elif kind == 'check':
        pen.ellipse((0, 0, w-1, h-1), fill=colors[0])
        pen.line((.28*w, .5*h, .47*w, .68*h, .74*w, .32*h),
                 fill=colors[1], width=round(w*.1), joint='curve')
    elif kind == 'ring':
        pen.ellipse((1, 1, w-2, h-2), outline=colors[0], width=round(.067*w))
    elif kind == 'info':
        color, = colors
        # 以像素边界的中线为轴，左右对称，避免缩放时笔画偏到一侧。
        pen.ellipse((1, 1, w-2, h-2), outline=color, width=max(1, round(.08*w)))
        inset = round(.445*w)
        pen.rounded_rectangle((inset, round(.24*h), w-1-inset, round(.57*h)),
                              radius=w//2-inset, fill=color)
        inset = round(.435*w)
        pen.ellipse((inset, round(.65*h), w-1-inset, round(.78*h)), fill=color)
    else:
        raise ValueError(kind)
    photo = ImageTk.PhotoImage(image.resize((width, height), Image.Resampling.LANCZOS), master=canvas)
    canvas._symbol_photo = photo
    canvas.create_image(x, y, image=photo, anchor='nw')


def has_nvdec_driver() -> bool:
    """Return True only on Windows when both NVIDIA NVDEC driver DLLs
    (nvcuda.dll and nvcuvid.dll) exist in the system directory
    (System32 under SystemRoot). Returns False on other platforms, when a
    DLL is missing, or on any error. File-existence check only: the DLLs are
    never loaded and no process is started.
    """
    if sys.platform != 'win32':
        return False
    try:
        sys_dir = os.path.join(os.environ.get('SystemRoot', r'C:\Windows'), 'System32')
        return (os.path.isfile(os.path.join(sys_dir, 'nvcuda.dll'))
                and os.path.isfile(os.path.join(sys_dir, 'nvcuvid.dll')))
    except Exception:
        return False


def d3d11_options(vendor):
    """Build ffmpeg D3D11VA hardware-decode options for a fallback GPU vendor.

    vendor must be 'amd' (PCI vendor id 0x1002) or 'intel' (0x8086); any other
    value raises ValueError. Returns the argument list selecting the d3d11va
    device named 'dz' for -init_hw_device / -hwaccel / -hwaccel_device.
    """
    ids = {'amd': '0x1002', 'intel': '0x8086'}
    if vendor not in ids:
        raise ValueError(f"d3d11_options: unsupported vendor {vendor!r}; expected 'amd' or 'intel'")
    vid = ids[vendor]
    return ["-init_hw_device", f"d3d11va=dz:,vendor_id={vid}",
            "-hwaccel", "d3d11va", "-hwaccel_device", "dz"]
