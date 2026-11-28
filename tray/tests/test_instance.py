from agent_deck_tray import instance


def test_second_copy_cannot_take_the_lock(tmp_path):
    path = tmp_path / "tray.lock"
    a = instance.Lock(path)
    assert a.acquire()
    assert not instance.Lock(path).acquire()
    assert instance.running_pid(path) is not None
    a.release()
    assert instance.running_pid(path) is None
    assert instance.Lock(path).acquire()
