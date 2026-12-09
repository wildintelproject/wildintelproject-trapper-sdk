"""Every public enum is in ``__all__`` (#230)."""
from enum import Enum

import trapper_client.enums as enums


def test_all_has_every_public_enum():
    public = {name for name, value in vars(enums).items()
              if isinstance(value, type) and issubclass(value, Enum) and value.__module__ == enums.__name__
              and not name.startswith("_")}
    assert public <= set(enums.__all__)
