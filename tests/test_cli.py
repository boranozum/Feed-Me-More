import io

from feedmemore.cli import print_banner


class Tty(io.StringIO):
    def isatty(self):
        return True


def test_banner_hidden_when_not_a_terminal():
    out = io.StringIO()
    print_banner(out)
    assert out.getvalue() == ""


def test_banner_plain_with_no_color(monkeypatch):
    monkeypatch.setenv("NO_COLOR", "1")
    out = Tty()
    print_banner(out)
    text = out.getvalue()
    assert "FEED ME MORE" in text
    assert "\033[" not in text


def test_banner_colored_on_terminal(monkeypatch):
    monkeypatch.delenv("NO_COLOR", raising=False)
    out = Tty()
    print_banner(out)
    assert "\033[38;2;255;74;28m" in out.getvalue()
