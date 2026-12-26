import pytest

from interactions.models.discord.components import (
    BaseComponent,
    ChannelSelectMenu,
    MentionableSelectMenu,
    RoleSelectMenu,
    SelectDefaultValues,
    UserSelectMenu,
)

__all__ = ()


@pytest.mark.parametrize(
    ("menu_type", "value_type"),
    [
        (UserSelectMenu, "user"),
        (RoleSelectMenu, "role"),
        (MentionableSelectMenu, "role"),
        (ChannelSelectMenu, "channel"),
    ],
)
def test_select_menu_keeps_default_values(menu_type, value_type) -> None:
    default = SelectDefaultValues(client=None, id=910496037708374016, type=value_type)
    payload = menu_type(custom_id="menu", default_values=[default]).to_dict()

    menu = BaseComponent.from_dict_factory(payload.copy())

    assert isinstance(menu, menu_type)
    assert menu.to_dict() == payload


@pytest.mark.parametrize("menu_type", [UserSelectMenu, RoleSelectMenu, MentionableSelectMenu, ChannelSelectMenu])
def test_select_menu_without_default_values(menu_type) -> None:
    payload = menu_type(custom_id="menu").to_dict()

    menu = BaseComponent.from_dict_factory(payload.copy())

    assert menu.default_values is None
    assert menu.to_dict() == payload
