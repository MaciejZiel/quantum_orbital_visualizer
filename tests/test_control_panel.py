import pytest

from quantum_orbital_visualizer.control_panel import OrbitalControlPanel
from quantum_orbital_visualizer.orbital_parameters import PRESET_STATES
from quantum_orbital_visualizer.orbital_sampler import orbital_label, validate_quantum_numbers


@pytest.fixture
def panel(qtbot):
    widget = OrbitalControlPanel()
    qtbot.addWidget(widget)
    return widget


def spins(panel) -> tuple[int, int, int]:
    return panel.n_spin.value(), panel.l_spin.value(), panel.m_spin.value()


def select_preset(panel, state: tuple[int, int, int]) -> None:
    panel.preset_combo.setCurrentText(orbital_label(*state))


def test_starts_on_3d_xz(panel) -> None:
    assert spins(panel) == (3, 2, 1)
    assert panel.preset_combo.currentText() == "3d xz"


def test_4f_preset_from_3d_sets_l_to_3(panel, qtbot) -> None:
    with qtbot.waitSignal(panel.parameters_changed, timeout=1000) as blocker:
        select_preset(panel, (4, 3, 0))
    assert spins(panel) == (4, 3, 0)
    emitted = blocker.args[0]
    assert (emitted.n, emitted.l, emitted.m) == (4, 3, 0)


@pytest.mark.parametrize("state", PRESET_STATES, ids=lambda s: orbital_label(*s))
def test_every_preset_works_starting_from_1s(panel, qtbot, state) -> None:
    select_preset(panel, (1, 0, 0))
    assert spins(panel) == (1, 0, 0)
    select_preset(panel, state)
    assert spins(panel) == state


def test_a_preset_change_emits_once(panel, qtbot) -> None:
    received = []
    panel.parameters_changed.connect(received.append)
    select_preset(panel, (4, 3, 0))
    qtbot.wait(50)
    assert len(received) == 1


def test_manual_state_without_a_preset_shows_custom(panel, qtbot) -> None:
    panel.n_spin.setValue(5)
    assert panel.preset_combo.currentIndex() == -1
    assert panel.preset_combo.placeholderText() == "Custom"


def test_manual_state_matching_a_preset_selects_it(panel) -> None:
    panel.m_spin.setValue(0)
    assert panel.preset_combo.currentText() == "3d z²"


def test_emitted_states_stay_valid_while_n_shrinks(panel, qtbot) -> None:
    received = []
    panel.parameters_changed.connect(received.append)
    panel.n_spin.setValue(7)
    panel.l_spin.setValue(6)
    panel.m_spin.setValue(-6)
    for n in range(6, 0, -1):
        panel.n_spin.setValue(n)
        qtbot.wait(5)
    qtbot.wait(20)
    assert received
    for parameters in received:
        validate_quantum_numbers(parameters.n, parameters.l, parameters.m, parameters.z)
    assert spins(panel) == (1, 0, 0)


def test_particle_slider_waits_until_dragging_pauses(panel, qtbot) -> None:
    received = []
    panel.parameters_changed.connect(received.append)
    for value in range(130, 200, 7):
        panel.particle_slider.setValue(value)
        qtbot.wait(10)
    assert panel.particle_value.text() == f"{panel.particle_slider.value()}k"
    assert received == []
    qtbot.waitUntil(lambda: len(received) == 1, timeout=1000)
    qtbot.wait(300)
    assert len(received) == 1
    assert received[0].particle_count == panel.particle_slider.value() * 1000


def test_glow_change_is_sent_right_away(panel, qtbot) -> None:
    with qtbot.waitSignal(panel.parameters_changed, timeout=100) as blocker:
        panel.glow_slider.setValue(30)
    assert blocker.args[0].glow == pytest.approx(0.30)


def test_nuclear_charge_is_part_of_the_state(panel, qtbot) -> None:
    with qtbot.waitSignal(panel.parameters_changed, timeout=1000) as blocker:
        panel.z_spin.setValue(2)
    assert blocker.args[0].z == 2


def test_state_summary_shows_label_and_mean_radius(panel, qtbot) -> None:
    assert panel.state_summary.text() == "3d xz, ⟨r⟩ = 10.5 a₀"
    panel.z_spin.setValue(2)
    assert panel.state_summary.text() == "3d xz, ⟨r⟩ = 5.25 a₀ (Z = 2)"


def test_legend_explains_colour_brightness_and_size(panel) -> None:
    from PySide6.QtGui import QTextDocument

    document = QTextDocument()
    document.setHtml(panel.legend.text())
    text = document.toPlainText()
    assert "ψ > 0" in text and "ψ < 0" in text
    assert "|ψ|²" in text
    assert "cube root" in text


def test_seed_sits_next_to_the_new_seed_button(panel) -> None:
    assert panel.seed_spin.parentWidget() is panel.randomize_button.parentWidget()
