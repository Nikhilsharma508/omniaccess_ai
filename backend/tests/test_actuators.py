import pytest
from unittest.mock import patch, MagicMock
from backend.src.actuators.mouse_keyboard import MouseKeyboardActuator
from backend.src.actuators.mac_automation import MacAutomationActuator

@pytest.fixture
def mouse_actuator():
    # Patch pyautogui so we don't actually move the real mouse during tests
    with patch('backend.src.actuators.mouse_keyboard.pyautogui') as mock_pyautogui:
        mock_pyautogui.size.return_value = (1920, 1080)
        mock_pyautogui.position.return_value = (500, 500)
        
        actuator = MouseKeyboardActuator()
        actuator.mock_pyautogui = mock_pyautogui
        yield actuator

def test_get_screen_size(mouse_actuator):
    assert mouse_actuator.get_screen_size() == (1920, 1080)

def test_clamp(mouse_actuator):
    # Test valid coordinates
    assert mouse_actuator._clamp(100, 100) == (100, 100)
    # Test out of bounds (should clamp to width-1, height-1)
    assert mouse_actuator._clamp(2000, 2000) == (1919, 1079)
    # Test negative
    assert mouse_actuator._clamp(-50, -50) == (0, 0)

def test_move_to_safe(mouse_actuator):
    mouse_actuator.move_to(2000, -100)
    # Should clamp to 1919, 0
    mouse_actuator.mock_pyautogui.moveTo.assert_called_with(1919, 0, duration=0.5)

def test_move_rel_safe(mouse_actuator):
    # Current pos is 500, 500
    mouse_actuator.move_rel(2000, -600)
    # 500 + 2000 = 2500 -> clamped to 1919
    # 500 - 600 = -100 -> clamped to 0
    mouse_actuator.mock_pyautogui.moveTo.assert_called_with(1919, 0, duration=0.5)

@pytest.fixture
def mac_actuator():
    with patch('backend.src.actuators.mac_automation.subprocess.run') as mock_run:
        mock_result = MagicMock()
        mock_result.stdout = "Mocked Output"
        mock_run.return_value = mock_result
        
        actuator = MacAutomationActuator()
        actuator.mock_run = mock_run
        yield actuator

def test_mac_switch_space(mac_actuator):
    mac_actuator.switch_space("left")
    mac_actuator.mock_run.assert_called_once()
    args, kwargs = mac_actuator.mock_run.call_args
    assert "osascript" in args[0]
    assert "123" in args[0][2] # 123 is left space keycode

def test_mac_switch_space_invalid(mac_actuator):
    with pytest.raises(ValueError):
        mac_actuator.switch_space("up")

def test_mac_set_volume(mac_actuator):
    mac_actuator.set_volume(150)
    args, kwargs = mac_actuator.mock_run.call_args
    # Should clamp to 100
    assert "output volume 100" in args[0][2]

def test_mac_set_volume_negative(mac_actuator):
    mac_actuator.set_volume(-10)
    args, kwargs = mac_actuator.mock_run.call_args
    # Should clamp to 0
    assert "output volume 0" in args[0][2]



