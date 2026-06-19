from qua_trade.cli import main


def test_cli_default_shows_available_commands(capsys):
    assert main([]) == 0
    captured = capsys.readouterr()
    assert "run-simulation" in captured.out
