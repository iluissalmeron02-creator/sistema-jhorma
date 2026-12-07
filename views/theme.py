import customtkinter as ctk

BG = "#F3F5F7"
PANEL = "#FFFFFF"
INK = "#182C3A"
MUTED = "#586D7B"
NAV = "#152C3B"
ACCENT = "#087F73"
HOVER = "#06675E"
LINE = "#D8E1E7"
DANGER = "#B63432"
WARNING = "#9B5600"


def setup():
    ctk.set_appearance_mode("light")
    ctk.set_default_color_theme("blue")


def font(size=14, bold=False):
    return ctk.CTkFont(family="Segoe UI", size=size, weight="bold" if bold else "normal")
