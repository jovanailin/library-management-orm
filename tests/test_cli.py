from library_manager.__main__ import main


def test_init_with_sample_data_then_summary(tmp_path, capsys):
    url = f"sqlite:///{tmp_path / 'library.db'}"
    assert main(["--database", url, "init", "--sample-data"]) == 0
    assert "Loaded 4 categories, 3 publishers, 9 authors, 12 books, 5 members." in capsys.readouterr().out

    assert main(["--database", url, "summary"]) == 0
    out = capsys.readouterr().out
    assert "titles: 12" in out and "copies: 22" in out and "members: 5" in out

    # loading twice is refused with a message, not a traceback
    assert main(["--database", url, "init", "--sample-data"]) == 1
    assert "already contains data" in capsys.readouterr().err


def test_database_url_from_the_environment(tmp_path, monkeypatch, capsys):
    url = f"sqlite:///{tmp_path / 'env.db'}"
    monkeypatch.setenv("LIBRARY_DATABASE_URL", url)
    assert main(["init"]) == 0
    assert str(tmp_path / "env.db") in capsys.readouterr().out
    assert (tmp_path / "env.db").exists()
