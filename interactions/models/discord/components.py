from collections import UserList
import contextlib
import uuid
from abc import abstractmethod
from typing import Any, Dict, Iterator, List, Optional, Sequence, Union, TYPE_CHECKING, overload
from typing_extensions import Self

import attrs
import discord_typings

import interactions.models.discord as d_models
from interactions.models.discord.snowflake import Snowflake, Snowflake_Type
from interactions.client.const import ACTION_ROW_MAX_ITEMS, MISSING
from interactions.client.mixins.serialization import DictSerializationMixin
from interactions.models.discord.base import DiscordObject
from interactions.models.discord.color import Color, process_color
from interactions.models.discord.emoji import PartialEmoji, process_emoji
from interactions.models.discord.enums import (
    ButtonStyle,
    ChannelType,
    ComponentType,
    SeparatorSpacingSize,
    UnfurledMediaItemLoadingState,
)

if TYPE_CHECKING:
    import interactions.models.discord

__all__ = (
    "TYPE_COMPONENT_MAPPING",
    "ActionRow",
    "BaseComponent",
    "BaseSelectMenu",
    "Button",
    "ChannelSelectMenu",
    "CollapsibleComponent",
    "CollapsibleItem",
    "ContainerComponent",
    "DefaultableSelectMenu",
    "FileComponent",
    "InteractiveComponent",
    "MediaGalleryComponent",
    "MediaGalleryItem",
    "MentionableSelectMenu",
    "RoleSelectMenu",
    "SectionComponent",
    "SelectDefaultValues",
    "SeparatorComponent",
    "StringSelectMenu",
    "StringSelectOption",
    "TextDisplayComponent",
    "ThumbnailComponent",
    "UnfurledMediaItem",
    "UserSelectMenu",
    "get_components_ids",
    "process_components",
    "spread_to_rows",
)


class UnfurledMediaItem(DictSerializationMixin):
    """
    A basic object for making media items.

    Attributes:
        url str: The source url of the media.
        proxy_url Optional[str]: A proxied url of the media. Only present when provided by Discord.
        height Optional[int]: The height of the media. Only present when provided by Discord.
        width Optional[int]: The width of the media. Only present when provided by Discord.
        content_type Optional[str]: The content type of the media. Only present when provided by Discord.
        loading_state Optional[UnfurledMediaItemLoadingState]: The loading state of the media.

    """

    url: str
    proxy_url: Optional[str] = None
    height: Optional[int] = None
    width: Optional[int] = None
    content_type: Optional[str] = None
    loading_state: Optional[UnfurledMediaItemLoadingState] = None

    def __init__(self, url: str):
        self.url = url

    @classmethod
    def from_dict(cls, data: dict) -> "UnfurledMediaItem":
        item = cls(data["url"])
        item.proxy_url = data.get("proxy_url")
        item.height = data.get("height")
        item.width = data.get("width")
        item.content_type = data.get("content_type")
        item.loading_state = (
            UnfurledMediaItemLoadingState(data.get("loading_state")) if data.get("loading_state") else None
        )
        return item

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__} url={self.url}>"

    def to_dict(self) -> Dict[str, Any]:
        return {"url": self.url}


class BaseComponent(DictSerializationMixin):
    """
    A base component class.

    !!! Warning
        This should never be directly instantiated.

    """

    type: ComponentType
    id: Optional[int] = None

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__} type={self.type}>"

    @classmethod
    @abstractmethod
    def from_dict(cls, data: dict) -> "BaseComponent":
        """
        Create a component from a dictionary.

        Args:
            data: the dictionary to create the component from

        Returns:
            The created component.

        """
        raise NotImplementedError

    @classmethod
    def from_dict_factory(
        cls,
        data: dict,
        *,
        alternate_mapping: dict[ComponentType, "BaseComponent"] | None = None,
    ) -> "BaseComponent":
        """
        Creates a component from a payload.

        Args:
            data: the payload from Discord
            alternate_mapping: an optional mapping of component types to classes

        """
        data.pop("hash", None)  # redundant

        component_type = data.pop("type", None)

        mapping = alternate_mapping or TYPE_COMPONENT_MAPPING

        if component_class := mapping.get(component_type, None):
            return component_class.from_dict(data)
        raise TypeError(f"Unsupported component type for {data} ({component_type}), please consult the docs.")


class InteractiveComponent(BaseComponent):
    """
    A base interactive component class.

    !!! Warning
        This should never be instantiated.

    """

    type: ComponentType
    custom_id: str

    def __eq__(self, other: Any) -> bool:
        if isinstance(other, dict):
            other = BaseComponent.from_dict_factory(other)
        return self.custom_id == other.custom_id and self.type == other.type

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__} type={self.type} custom_id={self.custom_id}>"


class ActionRow(BaseComponent):
    """
    Represents an action row.

    Attributes:
        components list[Dict | BaseComponent]: A sequence of components contained within this action row

    """

    def __init__(self, *components: Dict | BaseComponent) -> None:
        if isinstance(components, (list, tuple)):
            # flatten user error
            components = list(components)

        self.components: list[Dict | BaseComponent] = [
            BaseComponent.from_dict_factory(c) if isinstance(c, dict) else c for c in components
        ]

        self.type: ComponentType = ComponentType.ACTION_ROW
        self._max_items = ACTION_ROW_MAX_ITEMS

    @classmethod
    def from_dict(cls, data: discord_typings.ActionRowData) -> "ActionRow":
        return cls(*data["components"])

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__} type={self.type} components={len(self.components)}>"

    def add_component(self, *components: dict | BaseComponent) -> None:
        """
        Add a component to this action row.

        Args:
            *components: The component(s) to add.

        """
        if isinstance(components, (list, tuple)):
            # flatten user error
            components = list(components)

        self.components.extend(BaseComponent.from_dict_factory(c) if isinstance(c, dict) else c for c in components)

    @classmethod
    def split_components(cls, *components: dict | BaseComponent, count_per_row: int = 5) -> list["ActionRow"]:
        """
        Split components into action rows.

        Args:
            *components: The components to split.
            count_per_row: The amount of components to have per row.

        Returns:
            A list of action rows.

        """
        buffer = []
        action_rows = []

        for component in components:
            c_type = component.type if hasattr(component, "type") else component["type"]
            if c_type in (
                ComponentType.STRING_SELECT,
                ComponentType.USER_SELECT,
                ComponentType.ROLE_SELECT,
                ComponentType.MENTIONABLE_SELECT,
                ComponentType.CHANNEL_SELECT,
            ):
                # Selects can only be in their own row
                if buffer:
                    action_rows.append(cls(*buffer))
                    buffer = []
                action_rows.append(cls(component))
            else:
                buffer.append(component)
                if len(buffer) >= count_per_row:
                    action_rows.append(cls(*buffer))
                    buffer = []

        if buffer:
            action_rows.append(cls(*buffer))
        return action_rows

    def to_dict(self) -> discord_typings.ActionRowData:
        return {
            "type": self.type.value,  # type: ignore
            "components": [c.to_dict() for c in self.components],
        }


class Button(InteractiveComponent):
    """
    Represents a discord ui button.

    Attributes:
        style optional[ButtonStyle, int]: Buttons come in a variety of styles to convey different types of actions.
        label optional[str]: The text that appears on the button, max 80 characters.
        emoji optional[Union[PartialEmoji, dict, str]]: The emoji that appears on the button.
        custom_id Optional[str]: A developer-defined identifier for the button, max 100 characters.
        sku_id: Optional[Snowflake_Type]: Identifier for a purchasable SKU, only available when using premium-style buttons
        url Optional[str]: A url for link-style buttons.
        disabled bool: Disable the button and make it not interactable, default false.

    """

    Styles: ButtonStyle = ButtonStyle

    def __init__(
        self,
        *,
        style: ButtonStyle | int,
        label: str | None = None,
        emoji: "PartialEmoji | str | None" = None,
        custom_id: str | None = None,
        sku_id: Snowflake_Type | None = None,
        url: str | None = None,
        disabled: bool = False,
    ) -> None:
        self.style: ButtonStyle = ButtonStyle(style)
        self.label: str | None = label
        self.emoji: "PartialEmoji | None" = emoji
        self.custom_id: str | None = custom_id
        self.sku_id: Snowflake_Type | None = sku_id
        self.url: str | None = url
        self.disabled: bool = disabled

        self.type: ComponentType = ComponentType.BUTTON

        if self.style == ButtonStyle.URL:
            if self.custom_id is not None:
                raise ValueError("URL buttons cannot have a custom_id.")
            if self.url is None:
                raise ValueError("URL buttons must have a url.")

        elif self.style == ButtonStyle.PREMIUM:
            if any(p is not None for p in (self.custom_id, self.url, self.emoji, self.label)):
                raise ValueError("Premium buttons cannot have a custom_id, url, emoji, or label.")
            if self.sku_id is None:
                raise ValueError("Premium buttons must have a sku_id.")

        elif self.custom_id is None:
            self.custom_id = str(uuid.uuid4())

        if self.style != ButtonStyle.PREMIUM and not self.label and not self.emoji:
            raise ValueError("Non-premium buttons must have a label or an emoji.")

        if isinstance(self.emoji, str):
            self.emoji = PartialEmoji.from_str(self.emoji)

    @classmethod
    def from_dict(cls, data: discord_typings.ButtonComponentData) -> "Button":
        emoji = process_emoji(data.get("emoji"))
        emoji = PartialEmoji.from_dict(emoji) if emoji else None
        return cls(
            style=ButtonStyle(data["style"]),
            label=data.get("label"),
            emoji=emoji,
            custom_id=data.get("custom_id"),
            sku_id=data.get("sku_id"),
            url=data.get("url"),
            disabled=data.get("disabled", False),
        )

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__} type={self.type} style={self.style} label={self.label} emoji={self.emoji} custom_id={self.custom_id} sku_id={self.sku_id} url={self.url} disabled={self.disabled}>"

    def to_dict(self) -> discord_typings.ButtonComponentData:
        emoji = self.emoji.to_dict() if self.emoji else None
        if emoji and hasattr(emoji, "to_dict"):
            emoji = emoji.to_dict()

        return {
            "type": self.type.value,  # type: ignore
            "style": self.style.value,  # type: ignore
            "label": self.label,
            "emoji": emoji,
            "custom_id": self.custom_id,
            "sku_id": self.sku_id,
            "url": self.url,
            "disabled": self.disabled,
        }


class BaseSelectMenu(InteractiveComponent):
    """
    Represents a select menu component

    Attributes:
        custom_id str: A developer-defined identifier for the button, max 100 characters.
        placeholder str: The custom placeholder text to show if nothing is selected, max 100 characters.
        min_values Optional[int]: The minimum number of items that must be chosen. (default 1, min 0, max 25)
        max_values Optional[int]: The maximum number of items that can be chosen. (default 1, max 25)
        disabled bool: Disable the select and make it not intractable, default false.
        type Union[ComponentType, int]: The type of component, as defined by discord. This cannot be modified.
        required bool: Whether this select menu is required to be filled out or not in modals.

    """

    def __init__(
        self,
        *,
        placeholder: str | None = None,
        min_values: int = 1,
        max_values: int = 1,
        custom_id: str | None = None,
        disabled: bool = False,
        required: bool = True,
    ) -> None:
        self.custom_id: str = custom_id or str(uuid.uuid4())
        self.placeholder: str | None = placeholder
        self.min_values: int = min_values
        self.max_values: int = max_values
        self.disabled: bool = disabled
        self.required: bool = required

        self.type: ComponentType = MISSING

    @classmethod
    def from_dict(cls, data: discord_typings.SelectMenuComponentData) -> "BaseSelectMenu":
        return cls(
            placeholder=data.get("placeholder"),
            min_values=data["min_values"],
            max_values=data["max_values"],
            custom_id=data["custom_id"],
            disabled=data.get("disabled", False),
            required=data.get("required", True),
        )

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__} type={self.type} custom_id={self.custom_id} placeholder={self.placeholder} min_values={self.min_values} max_values={self.max_values} disabled={self.disabled} required={self.required}>"

    def to_dict(self) -> discord_typings.SelectMenuComponentData:
        return {
            "type": self.type.value,  # type: ignore
            "custom_id": self.custom_id,
            "placeholder": self.placeholder,
            "min_values": self.min_values,
            "max_values": self.max_values,
            "disabled": self.disabled,
            "required": self.required,
        }


@attrs.define(eq=False, order=False, hash=False, slots=False)
class SelectDefaultValues(DiscordObject):
    id: Snowflake
    """ID of a user, role, or channel"""
    type: str
    """Type of value that id represents. Either "user", "role", or "channel"""

    @classmethod
    def from_object(cls, obj: DiscordObject) -> "SelectDefaultValues":
        """Create a default value from a discord object."""
        match obj:
            case d_models.User():
                return cls(client=obj._client, id=obj.id, type="user")
            case d_models.Member():
                return cls(client=obj._client, id=obj.id, type="user")
            case d_models.BaseChannel():
                return cls(client=obj._client, id=obj.id, type="channel")
            case d_models.Role():
                return cls(client=obj._client, id=obj.id, type="role")
            case _:
                raise TypeError(
                    f"Cannot convert {obj} of type {type(obj)} to a SelectDefaultValues - Expected User, Channel, Member, or Role"
                )


class DefaultableSelectMenu(BaseSelectMenu):
    default_values: (
        list[
            Union[
                "interactions.models.discord.BaseUser",
                "interactions.models.discord.Role",
                "interactions.models.discord.BaseChannel",
                "interactions.models.discord.Member",
                SelectDefaultValues,
            ]
        ]
        | None
    ) = None

    def __init__(
        self,
        defaults: (
            list[
                Union[
                    "interactions.models.discord.BaseUser",
                    "interactions.models.discord.Role",
                    "interactions.models.discord.BaseChannel",
                    "interactions.models.discord.Member",
                    SelectDefaultValues,
                ]
            ]
            | None
        ) = None,
        **kwargs,
    ) -> None:
        super().__init__(**kwargs)
        self.default_values = defaults

    def add_default_value(
        self,
        value: Union[
            "interactions.models.discord.BaseUser",
            "interactions.models.discord.Role",
            "interactions.models.discord.BaseChannel",
            "interactions.models.discord.Member",
            SelectDefaultValues,
        ],
    ) -> None:
        if self.default_values is None:
            self.default_values = []
        self.default_values.append(value)

    def to_dict(self) -> discord_typings.SelectMenuComponentData:
        data = super().to_dict()
        if self.default_values is not None:
            data["default_values"] = [  # type: ignore # waiting on discord typings to update
                (
                    value.to_dict()
                    if isinstance(value, SelectDefaultValues)
                    else SelectDefaultValues.from_object(value).to_dict()
                )
                for value in self.default_values
            ]

        # Discord handles the type checking, no need to do it here
        return data


class StringSelectOption(BaseComponent):
    """
    Represents a select option.

    Attributes:
        label str: The label (max 80 characters)
        value str: The value of the select, this is whats sent to your bot
        description Optional[str]: A description of this option
        emoji Optional[Union[PartialEmoji, dict, str]: An emoji to show in this select option
        default bool: Is this option selected by default

    """

    def __init__(
        self,
        *,
        label: str,
        value: str,
        description: str | None = None,
        emoji: "PartialEmoji | str | None" = None,
        default: bool = False,
    ) -> None:
        self.label: str = label
        self.value: str = value
        self.description: str | None = description
        self.emoji: PartialEmoji | None = emoji
        self.default: bool = default

        if isinstance(self.emoji, str):
            self.emoji = PartialEmoji.from_str(self.emoji)

    @classmethod
    def converter(cls, value: Any) -> "StringSelectOption":
        if isinstance(value, StringSelectOption):
            return value
        if isinstance(value, dict):
            return cls.from_dict(value)

        if isinstance(value, str):
            return cls(label=value, value=value)

        with contextlib.suppress(TypeError):
            possible_iter = iter(value)

            return cls(label=possible_iter[0], value=possible_iter[1])
        raise TypeError(f"Cannot convert {value} of type {type(value)} to a SelectOption")

    @classmethod
    def from_dict(cls, data: discord_typings.SelectMenuOptionData) -> "StringSelectOption":
        emoji = process_emoji(data.get("emoji"))
        emoji = PartialEmoji.from_dict(emoji) if emoji else None
        return cls(
            label=data["label"],
            value=data["value"],
            description=data.get("description"),
            emoji=emoji,
            default=data.get("default", False),
        )

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__} label={self.label} value={self.value} description={self.description} emoji={self.emoji} default={self.default}>"

    def to_dict(self) -> discord_typings.SelectMenuOptionData:
        emoji = self.emoji.to_dict() if self.emoji else None
        if emoji and hasattr(emoji, "to_dict"):
            emoji = emoji.to_dict()

        return {
            "label": self.label,
            "value": self.value,
            "description": self.description,
            "emoji": emoji,
            "default": self.default,
        }


class StringSelectMenu(BaseSelectMenu):
    """
    Represents a string select component.

    Attributes:
        options List[dict]: The choices in the select, max 25.
        custom_id str: A developer-defined identifier for the select, max 100 characters.
        placeholder str: The custom placeholder text to show if nothing is selected, max 100 characters.
        min_values Optional[int]: The minimum number of items that must be chosen. (default 1, min 0, max 25)
        max_values Optional[int]: The maximum number of items that can be chosen. (default 1, max 25)
        disabled bool: Disable the select and make it not intractable, default false.
        type Union[ComponentType, int]: The type of component, as defined by discord. This cannot be modified.
        required bool: Whether this select menu is required to be filled out or not in modals.

    """

    def __init__(
        self,
        *options: StringSelectOption
        | str
        | discord_typings.SelectMenuOptionData
        | list[StringSelectOption | str | discord_typings.SelectMenuOptionData],
        placeholder: str | None = None,
        min_values: int = 1,
        max_values: int = 1,
        custom_id: str | None = None,
        disabled: bool = False,
        required: bool = True,
    ) -> None:
        super().__init__(
            placeholder=placeholder,
            min_values=min_values,
            max_values=max_values,
            custom_id=custom_id,
            disabled=disabled,
            required=required,
        )
        if isinstance(options, (list, tuple)) and len(options) == 1 and isinstance(options[0], (list, tuple)):
            # user passed in a list of options, expand it out
            options = options[0]

        self.options: list[StringSelectOption] = [StringSelectOption.converter(option) for option in options]
        self.type: ComponentType = ComponentType.STRING_SELECT

    @classmethod
    def from_dict(cls, data: discord_typings.SelectMenuComponentData) -> "StringSelectMenu":
        return cls(
            *data["options"],
            placeholder=data.get("placeholder"),
            min_values=data["min_values"],
            max_values=data["max_values"],
            custom_id=data["custom_id"],
            disabled=data.get("disabled", False),
            required=data.get("required", True),
        )

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__} type={self.type} custom_id={self.custom_id} placeholder={self.placeholder} min_values={self.min_values} max_values={self.max_values} disabled={self.disabled} required={self.required} options={self.options}>"

    def to_dict(self) -> discord_typings.SelectMenuComponentData:
        return {
            **super().to_dict(),
            "options": [option.to_dict() for option in self.options],
        }


class UserSelectMenu(DefaultableSelectMenu):
    """
    Represents a user select component.

    Attributes:
        placeholder str: The custom placeholder text to show if nothing is selected, max 100 characters.
        min_values Optional[int]: The minimum number of items that must be chosen. (default 1, min 0, max 25)
        max_values Optional[int]: The maximum number of items that can be chosen. (default 1, max 25)
        custom_id str: A developer-defined identifier for the select, max 100 characters.
        default_values list[BaseUser, Member, SelectDefaultValues]: A list of default values to pre-select in the select.
        disabled bool: Disable the select and make it not intractable, default false.
        type Union[ComponentType, int]: The type of component, as defined by discord. This cannot be modified.
        required bool: Whether this select menu is required to be filled out or not in modals.

    """

    def __init__(
        self,
        *,
        placeholder: str | None = None,
        min_values: int = 1,
        max_values: int = 1,
        custom_id: str | None = None,
        default_values: (
            list[
                Union[
                    "interactions.models.discord.BaseUser",
                    "interactions.models.discord.Member",
                    SelectDefaultValues,
                ],
            ]
            | None
        ) = None,
        disabled: bool = False,
        required: bool = True,
    ) -> None:
        super().__init__(
            placeholder=placeholder,
            min_values=min_values,
            max_values=max_values,
            custom_id=custom_id,
            disabled=disabled,
            required=required,
            defaults=default_values,
        )

        self.type: ComponentType = ComponentType.USER_SELECT


class RoleSelectMenu(DefaultableSelectMenu):
    """
    Represents a role select component.

    Attributes:
        placeholder str: The custom placeholder text to show if nothing is selected, max 100 characters.
        min_values Optional[int]: The minimum number of items that must be chosen. (default 1, min 0, max 25)
        max_values Optional[int]: The maximum number of items that can be chosen. (default 1, max 25)
        custom_id str: A developer-defined identifier for the select, max 100 characters.
        default_values list[Role, SelectDefaultValues]: A list of default values to pre-select in the select.
        disabled bool: Disable the select and make it not intractable, default false.
        type Union[ComponentType, int]: The type of component, as defined by discord. This cannot be modified.
        required bool: Whether this select menu is required to be filled out or not in modals.

    """

    def __init__(
        self,
        *,
        placeholder: str | None = None,
        min_values: int = 1,
        max_values: int = 1,
        custom_id: str | None = None,
        disabled: bool = False,
        required: bool = True,
        default_values: (
            list[
                Union[
                    "interactions.models.discord.Role",
                    SelectDefaultValues,
                ],
            ]
            | None
        ) = None,
    ) -> None:
        super().__init__(
            placeholder=placeholder,
            min_values=min_values,
            max_values=max_values,
            custom_id=custom_id,
            disabled=disabled,
            required=required,
            defaults=default_values,
        )

        self.type: ComponentType = ComponentType.ROLE_SELECT


class MentionableSelectMenu(DefaultableSelectMenu):
    """
    Represents a mentional select component, which includes users, roles, and channels.

    Attributes:
        placeholder str: The custom placeholder text to show if nothing is selected, max 100 characters.
        min_values Optional[int]: The minimum number of items that must be chosen. (default 1, min 0, max 25)
        max_values Optional[int]: The maximum number of items that can be chosen. (default 1, max 25)
        custom_id str: A developer-defined identifier for the select, max 100 characters.
        default_values list[BaseUser, Role, BaseChannel, Member, SelectDefaultValues]: A list of default values to pre-select in the select.
        disabled bool: Disable the select and make it not intractable, default false.
        type Union[ComponentType, int]: The type of component, as defined by discord. This cannot be modified.
        required bool: Whether this select menu is required to be filled out or not in modals.

    """

    def __init__(
        self,
        *,
        placeholder: str | None = None,
        min_values: int = 1,
        max_values: int = 1,
        custom_id: str | None = None,
        disabled: bool = False,
        required: bool = True,
        default_values: (
            list[
                Union[
                    "interactions.models.discord.BaseUser",
                    "interactions.models.discord.Role",
                    "interactions.models.discord.BaseChannel",
                    "interactions.models.discord.Member",
                    SelectDefaultValues,
                ],
            ]
            | None
        ) = None,
    ) -> None:
        super().__init__(
            placeholder=placeholder,
            min_values=min_values,
            max_values=max_values,
            custom_id=custom_id,
            disabled=disabled,
            required=required,
            defaults=default_values,
        )

        self.type: ComponentType = ComponentType.MENTIONABLE_SELECT


class ChannelSelectMenu(DefaultableSelectMenu):
    """
    Represents a chanel select component.

    Attributes:
        placeholder str: The custom placeholder text to show if nothing is selected, max 100 characters.
        min_values Optional[int]: The minimum number of items that must be chosen. (default 1, min 0, max 25)
        max_values Optional[int]: The maximum number of items that can be chosen. (default 1, max 25)
        custom_id str: A developer-defined identifier for the select, max 100 characters.
        default_values list[BaseChannel, SelectDefaultValues]: A list of default values to pre-select in the select.
        disabled bool: Disable the select and make it not intractable, default false.
        type Union[ComponentType, int]: The type of component, as defined by discord. This cannot be modified.
        required bool: Whether this select menu is required to be filled out or not in modals.

    """

    def __init__(
        self,
        *,
        channel_types: list[ChannelType] | None = None,
        placeholder: str | None = None,
        min_values: int = 1,
        max_values: int = 1,
        custom_id: str | None = None,
        disabled: bool = False,
        required: bool = True,
        default_values: (
            list[
                Union[
                    "interactions.models.discord.BaseChannel",
                    SelectDefaultValues,
                ],
            ]
            | None
        ) = None,
    ) -> None:
        super().__init__(
            placeholder=placeholder,
            min_values=min_values,
            max_values=max_values,
            custom_id=custom_id,
            disabled=disabled,
            required=required,
            defaults=default_values,
        )

        self.channel_types: list[ChannelType] | None = channel_types or []
        self.type: ComponentType = ComponentType.CHANNEL_SELECT

    ChannelTypes: ChannelType = ChannelType

    @classmethod
    def from_dict(cls, data: discord_typings.SelectMenuComponentData) -> "ChannelSelectMenu":
        return cls(
            placeholder=data.get("placeholder"),
            min_values=data["min_values"],
            max_values=data["max_values"],
            custom_id=data["custom_id"],
            disabled=data.get("disabled", False),
            required=data.get("required", True),
            channel_types=data.get("channel_types", []),
        )

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__} type={self.type} custom_id={self.custom_id} placeholder={self.placeholder} min_values={self.min_values} max_values={self.max_values} disabled={self.disabled} required={self.required} channel_types={self.channel_types}>"

    def to_dict(self) -> discord_typings.SelectMenuComponentData:
        return {
            **super().to_dict(),
            "channel_types": self.channel_types,
        }


class SectionComponent(BaseComponent):
    """
    A top-level layout component that allows you to join text contextually with an accessory.

    Attributes:
        components list[TextDisplayComponent]: The text components to include in this section.
        accessory Button | ThumbnailComponent: The accessory to include in this section.
        type Union[ComponentType, int]: The type of component, as defined by discord. This cannot be modified.

    """

    components: "list[TextDisplayComponent]"
    accessory: "Button | ThumbnailComponent"

    def __init__(
        self,
        *,
        components: "list[TextDisplayComponent] | TextDisplayComponent | None" = None,
        accessory: "Button | ThumbnailComponent",
    ):
        if isinstance(components, TextDisplayComponent):
            components = [components]

        self.components = components or []
        self.accessory = accessory
        self.type = ComponentType.SECTION

    @classmethod
    def from_dict(cls, data: dict) -> "SectionComponent":
        return cls(
            components=[BaseComponent.from_dict_factory(component) for component in data["components"]], accessory=BaseComponent.from_dict_factory(data["accessory"])  # type: ignore
        )

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__} type={self.type} components={self.components} accessory={self.accessory}>"

    def to_dict(self) -> dict:
        return {
            "type": self.type.value,
            "components": [c.to_dict() for c in self.components],
            "accessory": self.accessory.to_dict(),
        }


class TextDisplayComponent(BaseComponent):
    """
    A top-level content component that allows you to add text to your message.

    Attributes:
        content str: Text that will be displayed, similar to a message.
        type Union[ComponentType, int]: The type of component, as defined by discord. This cannot be modified.

    """

    content: str

    def __init__(self, content: str):
        self.content = content
        self.type = ComponentType.TEXT_DISPLAY

    @classmethod
    def from_dict(cls, data: dict) -> "TextDisplayComponent":
        return cls(data["content"])

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__} type={self.type} style={self.content}>"

    def to_dict(self) -> dict:
        return {
            "type": self.type.value,
            "content": self.content,
        }


class ThumbnailComponent(BaseComponent):
    """
    A content component that is a small image only usable as an accessory in a section.

    Attributes:
        media UnfurledMediaItem: The media item to display as a thumbnail.
        description Optional[str]: An optional description to show below the thumbnail.
        spoiler bool: Whether the thumbnail should be marked as a spoiler, default false.
        type Union[ComponentType, int]: The type of component, as defined by discord. This cannot be modified.

    """

    media: UnfurledMediaItem
    description: Optional[str] = None
    spoiler: bool = False

    def __init__(self, media: UnfurledMediaItem | str, *, description: Optional[str] = None, spoiler: bool = False):
        self.media = media if isinstance(media, UnfurledMediaItem) else UnfurledMediaItem(url=media)
        self.description = description
        self.spoiler = spoiler
        self.type = ComponentType.THUMBNAIL

    @classmethod
    def from_dict(cls, data: dict) -> "ThumbnailComponent":
        return cls(
            media=UnfurledMediaItem.from_dict(data["media"]),
            description=data.get("description"),
            spoiler=data.get("spoiler", False),
        )

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__} type={self.type} media={self.media} description={self.description} spoiler={self.spoiler}>"

    def to_dict(self) -> dict:
        return {
            "type": self.type.value,
            "media": self.media.to_dict(),
            "description": self.description,
            "spoiler": self.spoiler,
        }


class MediaGalleryItem(DictSerializationMixin):
    """
    A basic object for displaying a media attachment.

    Attributes:
        media UnfurledMediaItem: The media item to display in the gallery.
        description Optional[str]: An optional description to show below the media.
        spoiler bool: Whether the media should be marked as a spoiler, default false.
        type Union[ComponentType, int]: The type of component, as defined by discord. This cannot be modified.

    """

    media: UnfurledMediaItem
    description: Optional[str] = None
    spoiler: bool = False

    def __init__(self, media: UnfurledMediaItem | str, *, description: Optional[str] = None, spoiler: bool = False):
        self.media = media if isinstance(media, UnfurledMediaItem) else UnfurledMediaItem(url=media)
        self.description = description
        self.spoiler = spoiler

    @classmethod
    def from_dict(cls, data: dict) -> "MediaGalleryItem":
        return cls(
            media=UnfurledMediaItem.from_dict(data["media"]),
            description=data.get("description"),
            spoiler=data.get("spoiler", False),
        )

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__} media={self.media} description={self.description} spoiler={self.spoiler}>"

    def to_dict(self) -> dict:
        return {
            "media": self.media.to_dict(),
            "description": self.description,
            "spoiler": self.spoiler,
        }


class MediaGalleryComponent(BaseComponent):
    """
    A top-level content component that allows you to display 1-10 media attachments in an organized gallery format.

    Attributes:
        items list[MediaGalleryItem]: A list of media gallery items to display, max 10.
        type Union[ComponentType, int]: The type of component, as defined by discord. This cannot be modified.

    """

    items: list[MediaGalleryItem]

    def __init__(self, items: list[MediaGalleryItem | str] | None = None):
        self.items = [i if isinstance(i, MediaGalleryItem) else MediaGalleryItem(i) for i in items] if items else []
        self.type = ComponentType.MEDIA_GALLERY

    @classmethod
    def from_dict(cls, data: dict) -> "MediaGalleryComponent":
        return cls([MediaGalleryItem.from_dict(item) for item in data["items"]])

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__} type={self.type} items={self.items}>"

    def to_dict(self) -> dict:
        return {
            "type": self.type.value,
            "items": [item.to_dict() for item in self.items],
        }


class FileComponent(BaseComponent):
    """
    A top-level component that allows you to display an uploaded file in a component.

    Attributes:
        file UnfurledMediaItem: The media item to display as a file.
        spoiler bool: Whether the file should be marked as a spoiler, default false.
        type Union[ComponentType, int]: The type of component, as defined by discord. This cannot be modified.

    """

    file: UnfurledMediaItem
    spoiler: bool = False

    def __init__(self, file: UnfurledMediaItem | str, *, spoiler: bool = False):
        self.file = file if isinstance(file, UnfurledMediaItem) else UnfurledMediaItem(url=file)
        self.spoiler = spoiler
        self.type = ComponentType.FILE

    @classmethod
    def from_dict(cls, data: dict) -> "FileComponent":
        return cls(file=UnfurledMediaItem.from_dict(data["file"]), spoiler=data.get("spoiler", False))

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__} type={self.type} file={self.file} spoiler={self.spoiler}>"

    def to_dict(self) -> dict:
        return {
            "type": self.type.value,
            "file": self.file.to_dict(),
            "spoiler": self.spoiler,
        }


class SeparatorComponent(BaseComponent):
    """
    A top-level layout component that adds vertical padding and visual division between other components.

    Attributes:
        divider bool: Whether this is a divider, which adds a horizontal line, default false.
        spacing SeparatorSpacingSize | int: The amount of vertical space to add, default SeparatorSpacingSize.SMALL.
        type Union[ComponentType, int]: The type of component, as defined by discord. This cannot be modified.

    """

    divider: bool = False
    spacing: SeparatorSpacingSize = SeparatorSpacingSize.SMALL

    def __init__(self, *, divider: bool = False, spacing: SeparatorSpacingSize | int = SeparatorSpacingSize.SMALL):
        self.divider = divider
        self.spacing = SeparatorSpacingSize(spacing)
        self.type = ComponentType.SEPARATOR

    @classmethod
    def from_dict(cls, data: dict) -> "SeparatorComponent":
        return cls(divider=data.get("divider", False), spacing=data.get("spacing", SeparatorSpacingSize.SMALL))

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__} type={self.type} divider={self.divider} spacing={self.spacing}>"

    def to_dict(self) -> dict:
        return {
            "type": self.type.value,
            "divider": self.divider,
            "spacing": self.spacing,
        }


class CollapsibleItem(DictSerializationMixin):
    """
    Represents subset of components that are held within a CollapsibleComponent.

    Attributes:
        components list[ActionRow | SectionComponent | TextDisplayComponent | MediaGalleryComponent | FileComponent | SeparatorComponent]: Components shown when the item is expanded; at least 1.
        label str: Text displayed for the item.
        description Optional[str]: An optional description text for the label.
        expanded Optional[bool]: Whether the item is expanded when the message is first displayed, default false.

    """

    label: str
    description: Optional[str] = None
    expanded: Optional[bool] = False

    def __init__(
        self,
        *components: ActionRow
        | SectionComponent
        | TextDisplayComponent
        | MediaGalleryComponent
        | FileComponent
        | SeparatorComponent,
        label: str,
        description: Optional[str] = None,
        expanded: bool = False,
    ):
        self.label = label
        self.data = list(components)
        self.description = description
        self.expanded = expanded

    @property
    def components(
        self,
    ) -> list[
        ActionRow | SectionComponent | TextDisplayComponent | MediaGalleryComponent | FileComponent | SeparatorComponent
    ]:
        return self.data

    @components.setter
    def components(
        self,
        value: list[
            ActionRow
            | SectionComponent
            | TextDisplayComponent
            | MediaGalleryComponent
            | FileComponent
            | SeparatorComponent
        ],
    ) -> None:
        self.data = value

    @classmethod
    def from_dict(cls, data: dict) -> Self:
        return cls(
            *[BaseComponent.from_dict_factory(component) for component in data["components"]],
            label=data["label"],
            description=data.get("description"),
            expanded=data.get("expanded", False),
        )

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__} label={self.label} components={self.components} description={self.description} expanded={self.expanded}>"

    def to_dict(self) -> dict:
        return {
            "label": self.label,
            "components": [component.to_dict() for component in self.components],
            "description": self.description,
            "expanded": self.expanded,
        }


class CollapsibleComponent(BaseComponent):
    """
    A top-level layout component that groups components into one or more items.

    Attributes:
        items list[CollapsibleItem]: The items to include in this Collapsible.
        type Union[ComponentType, int]: The type of component, as defined by discord. This cannot be modified.

    """

    items: list[CollapsibleItem]

    def __init__(self, *items: CollapsibleItem):
        self.items = list(items)
        self.type = ComponentType.COLLAPSIBLE

    @classmethod
    def from_dict(cls, data: dict) -> Self:
        return cls(*[CollapsibleItem.from_dict(item) for item in data["items"]])

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__} type={self.type} items={self.items}>"

    def to_dict(self) -> dict:
        return {
            "type": self.type.value,
            "items": [item.to_dict() for item in self.items],
        }


class ContainerComponent(
    BaseComponent,
    UserList[
        ActionRow
        | SectionComponent
        | TextDisplayComponent
        | MediaGalleryComponent
        | FileComponent
        | SeparatorComponent
        | CollapsibleComponent
    ],
):
    """
    A top-level layout component. Containers are visually distinct from surrounding components and have an optional customizable color bar.

    Attributes:
        components list[ActionRow | SectionComponent | TextDisplayComponent | MediaGalleryComponent | FileComponent | SeparatorComponent | CollapsibleComponent]: The components to include in this container.
        accent_color Optional[int]: The color of the container as an integer value, default None.
        spoiler bool: Whether the container should be marked as a spoiler, default false.
        type Union[ComponentType, int]: The type of component, as defined by discord. This cannot be modified.

    """

    accent_color: Optional[int] = None
    spoiler: bool = False

    def __init__(
        self,
        *components: ActionRow
        | SectionComponent
        | TextDisplayComponent
        | MediaGalleryComponent
        | FileComponent
        | SeparatorComponent
        | CollapsibleComponent,
        accent_color: Optional[int | str | Color] = None,
        spoiler: bool = False,
    ):
        self.data = list(components)
        self.accent_color = process_color(accent_color)
        self.spoiler = spoiler
        self.type = ComponentType.CONTAINER

    @property
    def components(
        self,
    ) -> list[
        ActionRow
        | SectionComponent
        | TextDisplayComponent
        | MediaGalleryComponent
        | FileComponent
        | SeparatorComponent
        | CollapsibleComponent
    ]:
        return self.data

    @components.setter
    def components(
        self,
        value: list[
            ActionRow
            | SectionComponent
            | TextDisplayComponent
            | MediaGalleryComponent
            | FileComponent
            | SeparatorComponent
            | CollapsibleComponent
        ],
    ) -> None:
        self.data = value

    @overload
    def __getitem__(
        self, i: int
    ) -> (
        ActionRow
        | SectionComponent
        | TextDisplayComponent
        | MediaGalleryComponent
        | FileComponent
        | SeparatorComponent
        | CollapsibleComponent
    ): ...

    @overload
    def __getitem__(self, i: slice) -> Self: ...

    def __getitem__(
        self, i: int | slice
    ) -> (
        Self
        | ActionRow
        | SectionComponent
        | TextDisplayComponent
        | MediaGalleryComponent
        | FileComponent
        | SeparatorComponent
        | CollapsibleComponent
    ):
        if isinstance(i, slice):
            return self.__class__(*self.data[i], accent_color=self.accent_color, spoiler=self.spoiler)
        return self.data[i]

    def __add__(self, other: Any) -> Self:
        if isinstance(other, ContainerComponent):
            return self.__class__(*(self.data + other.data), accent_color=self.accent_color, spoiler=self.spoiler)
        if isinstance(other, UserList):
            return self.__class__(*(self.data + other.data), accent_color=self.accent_color, spoiler=self.spoiler)
        if isinstance(other, type(self.data)):
            return self.__class__(*(self.data + other), accent_color=self.accent_color, spoiler=self.spoiler)
        return self.__class__(*(self.data + list(other)), accent_color=self.accent_color, spoiler=self.spoiler)

    def __radd__(self, other: Any) -> Self:
        if isinstance(other, ContainerComponent):
            return self.__class__(*(self.data + other.data), accent_color=other.accent_color, spoiler=other.spoiler)
        if isinstance(other, UserList):
            return self.__class__(*(other.data + self.data), accent_color=self.accent_color, spoiler=self.spoiler)
        if isinstance(other, type(self.data)):
            return self.__class__(*(other + self.data), accent_color=self.accent_color, spoiler=self.spoiler)
        return self.__class__(*(list(other) + self.data), accent_color=self.accent_color, spoiler=self.spoiler)

    def __mul__(self, n: int) -> Self:
        return self.__class__(*(self.data * n), accent_color=self.accent_color, spoiler=self.spoiler)

    __rmul__ = __mul__

    def copy(self) -> Self:
        return self.__class__(*self.data, accent_color=self.accent_color, spoiler=self.spoiler)

    @classmethod
    def from_dict(cls, data: dict) -> Self:
        return cls(
            *[BaseComponent.from_dict_factory(component) for component in data["components"]],
            accent_color=data.get("accent_color"),
            spoiler=data.get("spoiler", False),
        )

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__} type={self.type} components={self.components} accent_color={self.accent_color} spoiler={self.spoiler}>"

    def to_dict(self) -> dict:
        return {
            "type": self.type.value,
            "components": [component.to_dict() for component in self.components],
            "accent_color": self.accent_color,
            "spoiler": self.spoiler,
        }


def process_components(
    components: Optional[
        Union[
            List[List[Union[BaseComponent, Dict]]],
            List[Union[BaseComponent, Dict]],
            BaseComponent,
            Dict,
        ]
    ],
) -> List[Dict]:
    """
    Process the passed components into a format discord will understand.

    Args:
        components: List of dict / components to process

    Returns:
        formatted dictionary for discord

    Raises:
        ValueError: Invalid components

    """
    if not components:
        # Its just empty, so nothing to process.
        return components

    if isinstance(components, dict):
        # If a naked dictionary is passed, assume the user knows what they're doing and send it blindly
        # after wrapping it in a list for discord
        return [components]

    if issubclass(type(components), BaseComponent):
        # Naked component was passed
        components = [components]

    if isinstance(components, list):
        if all(isinstance(c, dict) for c in components):
            # user has passed a list of dicts, this is the correct format, blindly send it
            return components

        if all(isinstance(c, list) for c in components):
            # list of lists... actionRow-less sending
            # note: we're assuming if someone passes a list of lists, they mean to use v1 components
            return [ActionRow(*row).to_dict() for row in components]

        if all(issubclass(type(c), InteractiveComponent) for c in components):
            # list of naked components
            return [ActionRow(*components).to_dict()]

        if all(isinstance(c, ActionRow) for c in components):
            # we have a list of action rows
            return [action_row.to_dict() for action_row in components]

        # assume just a list of components
        return [c if isinstance(c, dict) else c.to_dict() for c in components]

    raise ValueError(f"Invalid components: {components}")


def spread_to_rows(*components: Union[ActionRow, Button, StringSelectMenu], max_in_row: int = 5) -> List[ActionRow]:
    """
    A helper function that spreads your components into `ActionRow`s of a set size.

    Args:
        *components: The components to spread, use `None` to explicit start a new row
        max_in_row: The maximum number of components in each row

    Returns:
        List[ActionRow] of components spread to rows

    Raises:
        ValueError: Too many or few components or rows

    """
    # todo: incorrect format errors
    if not components or len(components) > 25:
        raise ValueError("Number of components should be between 1 and 25.")
    return ActionRow.split_components(*components, count_per_row=max_in_row)


def get_components_ids(component: Union[str, dict, list, InteractiveComponent, Sequence]) -> Iterator[str]:
    """
    Creates a generator with the `custom_id` of a component or list of components.

    Args:
        component: Objects to get `custom_id`s from

    Returns:
        Generator with the `custom_id` of a component or list of components.

    Raises:
        ValueError: Unknown component type

    """
    if isinstance(component, str):
        yield component
    elif isinstance(component, dict):
        if component["type"] == ComponentType.actionrow:
            yield from (comp["custom_id"] for comp in component["components"] if "custom_id" in comp)
        elif "custom_id" in component:
            yield component["custom_id"]
    elif c_id := getattr(component, "custom_id", None):
        yield c_id
    elif isinstance(component, ActionRow):
        yield from (comp_id for comp in component.components for comp_id in get_components_ids(comp))

    elif isinstance(component, list):
        yield from (comp_id for comp in component for comp_id in get_components_ids(comp))
    else:
        raise ValueError(f"Unknown component type of {component} ({type(component)}). " f"Expected str, dict or list")


TYPE_COMPONENT_MAPPING = {
    ComponentType.ACTION_ROW: ActionRow,
    ComponentType.BUTTON: Button,
    ComponentType.STRING_SELECT: StringSelectMenu,
    ComponentType.USER_SELECT: UserSelectMenu,
    ComponentType.CHANNEL_SELECT: ChannelSelectMenu,
    ComponentType.ROLE_SELECT: RoleSelectMenu,
    ComponentType.MENTIONABLE_SELECT: MentionableSelectMenu,
    ComponentType.SECTION: SectionComponent,
    ComponentType.TEXT_DISPLAY: TextDisplayComponent,
    ComponentType.THUMBNAIL: ThumbnailComponent,
    ComponentType.MEDIA_GALLERY: MediaGalleryComponent,
    ComponentType.FILE: FileComponent,
    ComponentType.SEPARATOR: SeparatorComponent,
    ComponentType.CONTAINER: ContainerComponent,
    ComponentType.COLLAPSIBLE: CollapsibleComponent,
}
