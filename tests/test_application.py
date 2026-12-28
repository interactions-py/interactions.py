from interactions.client.client import Client
from interactions.models.discord.application import Application
from tests.consts import SAMPLE_APPLICATION_DATA, SAMPLE_USER_DATA

__all__ = ()


def test_approximate_counts() -> None:
    data = {
        **SAMPLE_APPLICATION_DATA(SAMPLE_USER_DATA()),
        "approximate_guild_count": 12,
        "approximate_user_install_count": 0,
        "approximate_user_authorization_count": 34,
    }
    app = Application.from_dict(data, Client())

    assert app.approximate_guild_count == 12
    assert app.approximate_user_install_count == 0
    assert app.approximate_user_authorization_count == 34


def test_approximate_counts_missing() -> None:
    app = Application.from_dict(SAMPLE_APPLICATION_DATA(SAMPLE_USER_DATA()), Client())

    assert app.approximate_guild_count is None
    assert app.approximate_user_install_count is None
    assert app.approximate_user_authorization_count is None
