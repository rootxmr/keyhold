import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PySide6.QtCore import QCoreApplication, QEvent  # noqa: E402
from PySide6.QtWidgets import QApplication, QDialog, QPushButton  # noqa: E402

from keyhold.ui.lock_screen import create_keyfile, read_keyfile  # noqa: E402
from keyhold.ui.vault_screen import MASK, EntryDialog, VaultScreen, _DetailRow  # noqa: E402
from keyhold.ui.widgets import SecureClipboard  # noqa: E402
from keyhold.vault import Entry, Vault  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def screen(qapp, tmp_path, fast_kdf):
    vault = Vault.create(tmp_path / "ui.keyhold", "master pw", params=fast_kdf)
    vault.add(Entry(title="Mail", username="me", password="hunter2", url="example.com"))
    s = VaultScreen(SecureClipboard())
    s.load(vault)
    yield s
    s.unload()
    s.deleteLater()


def _rows(screen) -> dict[str, _DetailRow]:
    page = screen._detail_host.widget()
    return {r._value: r for r in page.findChildren(_DetailRow)}


def _button(screen, text: str) -> QPushButton:
    page = screen._detail_host.widget()
    return next(b for b in page.findChildren(QPushButton) if b.text() == text)


def test_show_reveals_password_not_other_rows(screen):
    _button(screen, "Show").click()
    rows = _rows(screen)
    assert rows["hunter2"]._text.text() == "hunter2"
    assert rows["example.com"]._text.text() == "example.com"
    _button(screen, "Hide").click()
    assert rows["hunter2"]._text.text() == MASK


def test_unload_discards_detail_page(screen):
    assert screen._detail_host.widget() is not None
    screen.unload()
    assert screen._detail_host.widget() is None


def test_entry_dialog_is_destroyed_after_closing(screen, monkeypatch):
    monkeypatch.setattr(EntryDialog, "exec", lambda self: QDialog.Rejected)
    screen._edit_current()
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    assert screen.findChildren(EntryDialog) == []


def test_create_keyfile_never_overwrites(tmp_path):
    path = tmp_path / "k.key"
    create_keyfile(str(path))
    original = read_keyfile(str(path))
    assert len(original) == 64
    with pytest.raises(FileExistsError):
        create_keyfile(str(path))
    assert read_keyfile(str(path)) == original
