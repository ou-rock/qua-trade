from qua_trade.cli import main
import pytest

def test_cli_stub(capsys):
    with pytest.raises(SystemExit) as excinfo:
        main()
    assert excinfo.value.code == 0
    captured = capsys.readouterr()
    assert "Welcome to qua-trade accept tool CLI stub." in captured.out
