"""What the commands read the states of a repository by."""

from collections.abc import Callable, Sequence

from .any_state import State
from .runner import Runner
from .seen import Gates

StatesReader = Callable[[Runner, str, Gates, str], Sequence[State]]
