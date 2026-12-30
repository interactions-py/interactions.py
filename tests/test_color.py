from interactions.models.discord.color import Color, process_color

__all__ = ()


def test_shorthand_hex_color() -> None:
    assert Color("#fff").hex == "#ffffff"
    assert Color("#abc").rgb == (0xAA, 0xBB, 0xCC)
    assert Color.from_hex("abc").hex == "#aabbcc"
    assert process_color("#abc") == 0xAABBCC


def test_full_hex_color_still_works() -> None:
    assert Color("#5865F2").hex == "#5865f2"
    assert Color.from_hex("5865f2").value == 0x5865F2
