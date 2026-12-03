from backend.rules.base import Rule


class FiveLineRule(Rule):
    id = "five"
    name = "五线连胜"
    description = "率先将自己的五段线首尾相连即可获胜，线链可以转弯。"

    def check_win_condition(self, room, new_line):
        if room.scores[new_line.owner_id] >= 5:
            return [new_line.owner_id], "five"
        return None


class LimitedMovesRule(Rule):
    id = "limited"
    name = "限步比长"
    description = "每人走完约定步数后，比较棋盘上各自最长的连续线段数，同分并列。"

    def check_win_condition(self, room, new_line):
        if room.move_count < room.turns_per_player * len(room.players):
            return None
        high_score = max(room.scores.values())
        winners = [pid for pid in room.players if room.scores[pid] == high_score]
        return winners, "limited"
