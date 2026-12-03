from abc import ABC, abstractmethod


class Rule(ABC):
    id: str
    name: str
    description: str

    @abstractmethod
    def check_win_condition(self, room, new_line):
        """结算时返回赢家席位和原因，未结束时返回空值。"""
