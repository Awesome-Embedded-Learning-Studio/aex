"""CPU animation primitives. Import optional features from their submodules."""

from .canvas import Canvas, Scene
from .model import Box, Face, Fonts, Point, Theme, clamp, mix

__all__ = ['Box', 'Canvas', 'Face', 'Fonts', 'Point', 'Scene', 'Theme', 'clamp', 'mix']
