from steadyclick.ui.collapsible import CollapsibleSection


def test_collapsed_by_default(qtbot):
    section = CollapsibleSection("Advanced")
    qtbot.addWidget(section)
    label = section.add_label("hidden stuff")
    section.show()
    assert section.is_expanded() is False
    assert section.content.isVisible() is False
    assert label.isVisible() is False


def test_expand_and_collapse(qtbot):
    section = CollapsibleSection("Advanced")
    qtbot.addWidget(section)
    section.show()
    section.set_expanded(True)
    assert section.is_expanded() is True
    assert section.content.isVisible() is True
    section.set_expanded(False)
    assert section.is_expanded() is False
    assert section.content.isVisible() is False


def test_header_button_toggles(qtbot):
    section = CollapsibleSection("Advanced")
    qtbot.addWidget(section)
    section.show()
    section.header_button.click()
    assert section.is_expanded() is True
    section.header_button.click()
    assert section.is_expanded() is False
