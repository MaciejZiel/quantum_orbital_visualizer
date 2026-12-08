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


def test_icon_urls_are_quoted_and_exist(qtbot) -> None:
    import re
    from pathlib import Path

    window = MainWindow()
    qtbot.addWidget(window)
    urls = re.findall(r"url\(([^)]*)\)", window.styleSheet())
    assert urls
    for url in urls:
        # Unquoted urls break on install paths with spaces, e.g. C:/Users/John Smith/...
        assert url.startswith('"') and url.endswith('"')
        assert Path(url.strip('"')).is_file()


def test_window_refits_to_the_screen_it_opens_on(qtbot) -> None:
    from PySide6.QtCore import QRect

    window = MainWindow()
    qtbot.addWidget(window)
    window.fit_to(QRect(0, 0, 1536, 864))
    assert window.height() <= 864 * 0.85
    window.fit_to(QRect(0, 0, 3840, 2160))
    assert (window.width(), window.height()) == (1460, 920)


def test_first_show_keeps_a_size_that_already_fits(qtbot) -> None:
    window = MainWindow()
    qtbot.addWidget(window)
    window.resize(760, 560)
    window.show()
    qtbot.waitExposed(window)
    assert (window.width(), window.height()) == (760, 560)
