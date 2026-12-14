import re

from pydantic import BaseModel, ConfigDict

DOOR_FIELD = "door"  # поле HouseTrim с видом полотна двери: у остальных полей none допустим
HEX_COLOR = re.compile(r"^#[0-9a-f]{6}$")  # цвет темы-якоря палитры (gf#510)


class Section(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
