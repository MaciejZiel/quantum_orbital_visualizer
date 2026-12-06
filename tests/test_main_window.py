from quantum_orbital_visualizer.main_window import MainWindow


def test_window_fits_the_available_screen(qtbot) -> None:
    window = MainWindow()
    qtbot.addWidget(window)
    available = window.screen().availableGeometry()
    assert window.width() <= available.width()
    assert window.height() <= available.height()


def test_renderer_detail_is_a_tooltip(qtbot) -> None:
    window = MainWindow()
    qtbot.addWidget(window)
    label = window.control_panel.renderer_label
    assert label.text().startswith("Software · ")
    assert label.toolTip()
