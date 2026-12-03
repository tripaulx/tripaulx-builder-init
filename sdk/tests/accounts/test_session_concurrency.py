"""Two refreshes of one token at the same moment: one rotation, one re-issue.

Real threads and real transactions, so the rows must be committed. Every
query runs in a worker thread with its own connection (autocommit, public
schema) while the test's own connection stays in its rolled-back
transaction. Every committed row is deleted at the end, the vault key the
encrypted e-mail may have created included.
"""

from collections.abc import Callable
import threading
from typing import Any

from django.contrib.auth import get_user_model
from django.db import connection
import pytest

from tripaulx.accounts.models import AuthSession
from tripaulx.accounts.services import sessions
from tripaulx.accounts.services.sessions.decode import PresentedToken
from tripaulx.vault.models import WorkspaceKey
from tripaulx.vault.services import keyring

EMAIL = "race@example.com"


def _in_thread(
    work: Callable[[], Any], barrier: threading.Barrier | None = None
) -> Any:
    """Run ``work`` in a new thread (own connection); return or raise its result."""
    box: list[Any] = []

    def target() -> None:
        try:
            connection.set_schema_to_public()
            if barrier is not None:
                barrier.wait(timeout=10)
            box.append(work())
        except Exception as exc:  # handed back to the caller
            box.append(exc)
        finally:
            connection.close()

    thread = threading.Thread(target=target)
    thread.start()
    thread.join(timeout=30)
    if isinstance(box[0], Exception):
        raise box[0]
    return box[0]


def _open() -> tuple[Any, str, set[Any]]:
    """Create a user and a session: its pk, a refresh token, the vault keys before."""
    keys = set(WorkspaceKey.objects.values_list("pk", flat=True))
    user = get_user_model().objects.create_user(email=EMAIL, password="race-pw-9831")
    session = sessions.open_session(user, None, "internal")
    return user.pk, sessions.pair(session)["refresh"], keys


def _cleanup(user_pk: Any, keys: set[Any]) -> None:
    """Raw deletes: the ORM cascade would visit workspace-only tables."""
    for model, column in ((AuthSession, "user_id"), (get_user_model(), "id")):
        table = connection.ops.quote_name(model._meta.db_table)
        with connection.cursor() as cursor:
            cursor.execute(f"DELETE FROM {table} WHERE {column} = %s", [user_pk])  # noqa: S608
    WorkspaceKey.objects.exclude(pk__in=keys).delete()
    keyring._CACHE.clear()


def _safe(raw: str, barrier: threading.Barrier) -> Any:
    """Refresh ``raw`` in its own thread after the barrier; the error if any."""
    try:
        return _in_thread(lambda: sessions.refresh(raw), barrier)
    except Exception as exc:  # reported by the assertion
        return exc


@pytest.mark.django_db
def test_concurrent_refreshes_converge_on_one_generation() -> None:
    user_pk, raw, keys = _in_thread(_open)
    try:
        barrier, results = threading.Barrier(2), []
        threads = [
            threading.Thread(target=lambda: results.append(_safe(raw, barrier)))
            for _ in range(2)
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=30)
        session = _in_thread(lambda: AuthSession.objects.get(user_id=user_pk))
    finally:
        _in_thread(lambda: _cleanup(user_pk, keys))
    assert all(isinstance(item, dict) for item in results), results
    assert len(results) == 2
    gens = {PresentedToken(item["refresh"], verify=False)["gen"] for item in results}
    assert gens == {2}
    assert session.generation == 2 and session.revoked_at is None
