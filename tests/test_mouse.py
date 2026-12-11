import steadyclick.core.mouse as mouse_mod
from steadyclick.core.mouse import PynputMouse, logical_to_physical, physical_to_logical


def test_coordinate_conversion_round_trip():
    assert logical_to_physical(450, 371, 1.25) == (562, 464)
    assert physical_to_logical(562, 464, 1.25) == (450, 371)
    assert logical_to_physical(100, 50, 1.0) == (100, 50)
    assert logical_to_physical(100, 50, 1.5) == (150, 75)
    assert physical_to_logical(150, 75, 1.5) == (100, 50)


class FakeController:
    def __init__(self):
        self._position = (0, 0)
        self.clicks = []

    @property
    def position(self):
        return self._position

    @position.setter
    def position(self, value):
        self._position = value

    def click(self, button):
        self.clicks.append(button)

    def release(self, button):
        pass


def test_pynput_mouse_move_scales_logical_to_physical(monkeypatch):
    monkeypatch.setattr(mouse_mod, "_screen_scale_at", lambda x, y, fallback=1.0: 1.25)
    controller = FakeController()
    mouse = PynputMouse(controller=controller)
    mouse.move(450, 371)
    # Windows/pynput expect physical pixels in a DPI-aware process.
    assert controller.position == (562, 464)


def test_pynput_mouse_position_reports_logical(monkeypatch):
    monkeypatch.setattr(mouse_mod, "_screen_scale_at", lambda x, y, fallback=1.0: 1.25)
    controller = FakeController()
    controller.position = (562, 464)
    mouse = PynputMouse(controller=controller)
    assert mouse.position() == (450, 371)
