from PySide6.QtGui import QFontDatabase

from steadyclick.ui.theme import build_stylesheet, register_bundled_fonts


def test_stylesheet_default_scale_base_size():
    css = build_stylesheet(False)
    assert "font-size: 14px" in css


def test_stylesheet_scales_font_sizes():
    css = build_stylesheet(False, scale=1.5)
    assert "font-size: 21px" in css  # 14 * 1.5
    assert "font-size: 33px" in css  # 22 * 1.5 title


def test_stylesheet_compact_density_reduces_padding():
    comfortable = build_stylesheet(False, density="comfortable")
    compact = build_stylesheet(False, density="compact")
    assert "padding: 7px 14px" in comfortable
    assert "padding: 7px 14px" not in compact


def test_stylesheet_contrast_differs_from_plain_light():
    plain = build_stylesheet(False)
    contrast = build_stylesheet(False, contrast=True)
    assert contrast != plain
    assert "#000000" in contrast or "#0B1220" in contrast


def test_bundled_fonts_register(qapp):
    loaded = register_bundled_fonts()
    assert loaded >= 1
    families = []
    for font_id in range(loaded):
        families.extend(QFontDatabase.applicationFontFamilies(font_id))
    assert any("Atkinson" in fam for fam in families), families


def test_font_family_system_omits_atkinson_first():
    css = build_stylesheet(False, font_family="system")
    assert '"Atkinson Hyperlegible"' not in css
    assert '"Segoe UI"' in css
    default_css = build_stylesheet(False, font_family="atkinson")
    assert default_css.index("Atkinson") < default_css.index("Segoe UI")
