import pytest

from app.load import only_load_running


def test_second_load_stops_with_a_clear_message_while_one_is_running():
    with only_load_running():
        with pytest.raises(SystemExit, match="already running"):
            with only_load_running():
                pass
