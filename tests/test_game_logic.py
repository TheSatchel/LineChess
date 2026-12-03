import unittest
from collections import Counter

from backend.bot import choose_move
from backend.core import LineSegment, Point
from backend.game_logic import Player, Room


class LineChessTests(unittest.TestCase):
    def table(self, mode="five", limit=10, seats=2, long_strokes=False):
        room = Room("table", "线棋", mode, seats, turns_per_player=limit)
        self.assertTrue(room.add_player(Player("甲", "p1", "#274b8b"))[0])
        self.assertTrue(room.add_player(Player("乙", "p2", "#a64536"))[0])
        if long_strokes:
            # 沿用大尺度棋形来观察几何规则，长度上限另有默认对局测试。
            for player in room.players.values():
                player.stroke_limit = 100
        return room

    def draw(self, room, player_id, start, end):
        line, message = room.add_line(player_id, Point(*start), Point(*end))
        self.assertIsNotNone(line, message)
        return line["id"]

    def snapshot(self, room):
        return room.get_state("p1")["payload"]

    def test_initial_cut_removes_one_and_follows_up_on_the_cutters_next_turn(self):
        room = self.table(long_strokes=True)
        left = self.draw(room, "p1", (0, 0), (0, 4))
        self.draw(room, "p2", (9, 1), (8, 1))
        top = self.draw(room, "p1", (0, 4), (4, 4))
        self.draw(room, "p2", (8, 1), (7, 1))
        right = self.draw(room, "p1", (4, 4), (4, 0))
        self.assertEqual(self.snapshot(room)["scores"]["p1"], 3)

        new = self.draw(room, "p2", (7, 1), (-1, 1))
        first = self.snapshot(room)
        self.assertNotIn(right, room.lines)
        self.assertTrue(next(line for line in first["lines"] if line["id"] == left)["pending_cut"])
        self.assertEqual(first["scores"]["p1"], 2)
        self.assertEqual(first["turn"], "p1")
        self.assertEqual(first["turn_cuts"], [])
        self.draw(room, "p1", (4, 0), (5, 0))
        board = self.snapshot(room)
        self.assertEqual(board["turn"], "p2")
        by_id = {line["id"]: line for line in board["lines"]}
        self.assertEqual(len(by_id), 5)
        self.assertNotIn(left, by_id)
        self.assertNotIn(right, by_id)
        self.assertIn(top, by_id)
        self.assertEqual(by_id[new]["start"], {"x": 7, "y": 1})
        self.assertEqual(by_id[new]["end"], {"x": -1, "y": 1})
        self.assertEqual(board["scores"], {"p1": 1, "p2": 3})
        self.assertEqual(first["last_move"]["captured_count"], 1)
        self.assertEqual(board["turn_cuts"], [{"owner_id": "p1", "cutter_id": "p2"}])

    def test_self_crossing_preserves_both_strokes_while_eating_the_opponent(self):
        room = self.table(long_strokes=True)
        own = self.draw(room, "p1", (0, 0), (4, 0))
        opponent = self.draw(room, "p2", (1, 2), (3, 2))
        self.draw(room, "p1", (4, 0), (4, 4))
        self.draw(room, "p2", (3, 2), (3, 3))
        self.draw(room, "p1", (4, 4), (2, 4))
        self.draw(room, "p2", (3, 3), (3, 4))
        crossing = self.draw(room, "p1", (2, 4), (2, -2))

        board = self.snapshot(room)
        self.assertIn(own, room.lines)
        self.assertIn(crossing, room.lines)
        self.assertNotIn(opponent, room.lines)
        self.assertEqual(board["last_move"]["captured_count"], 1)
        self.assertEqual(board["scores"], {"p1": 4, "p2": 2})

    def test_endpoint_contacts_leave_both_lines_on_board(self):
        room = self.table(long_strokes=True)
        self.draw(room, "p1", (0, 0), (4, 0))
        self.draw(room, "p2", (2, 2), (2, 0))
        self.draw(room, "p1", (4, 0), (4, 2))
        self.draw(room, "p2", (2, 0), (4, 2))
        board = self.snapshot(room)
        self.assertEqual(len(board["lines"]), 4)
        self.assertEqual(board["scores"], {"p1": 2, "p2": 2})

    def test_rejected_stroke_changes_neither_board_nor_turn(self):
        room = self.table(long_strokes=True)
        self.draw(room, "p1", (0, 0), (4, 0))
        self.draw(room, "p2", (2, 2), (2, 0))
        before = self.snapshot(room)
        invalid = [
            ("p2", (2, 0), (0, 1)),  # 还没有轮到乙。
            ("p1", (3, 1), (0, 1)),  # 没从上一笔的终点起笔。
            ("p1", (4, 0), (4, 0)),  # 起点和终点重合。
            ("p1", (4, 0), (1, 0)),  # 覆盖已有线段。
        ]
        for player_id, start, end in invalid:
            with self.subTest(player_id=player_id, start=start, end=end):
                line, message = room.add_line(player_id, Point(*start), Point(*end))
                self.assertIsNone(line)
                self.assertTrue(message)
                self.assertEqual(self.snapshot(room), before)

    def test_bent_five_wins_when_it_reconnects_previously_separated_strokes(self):
        room = self.table(long_strokes=True)
        self.draw(room, "p1", (0, 0), (1, 0))
        self.draw(room, "p2", (2, 2), (2, 6))
        self.draw(room, "p1", (1, 0), (2, 0))
        self.draw(room, "p2", (2, 6), (7, 6))
        self.draw(room, "p1", (2, 0), (4, 0))
        self.draw(room, "p2", (7, 6), (7, 1))
        self.draw(room, "p1", (4, 0), (4, 4))
        self.draw(room, "p2", (7, 1), (3, 1))  # 甲的第四笔被吃掉。
        self.draw(room, "p1", (4, 4), (0, 4))  # 甲吃掉乙的首笔。
        self.draw(room, "p2", (3, 1), (3, 2))
        self.assertEqual(self.snapshot(room)["scores"], {"p1": 3, "p2": 4})

        self.draw(room, "p1", (0, 4), (0, 0))  # 接回首笔的起点，两段旧线重新连通。
        final = self.snapshot(room)
        self.assertEqual(final["scores"], {"p1": 5, "p2": 4})
        self.assertEqual(final["room_state"], "FINISHED")
        self.assertEqual(final["winner_ids"], ["p1"])
        self.assertEqual(final["finish_reason"], "five")
        self.assertIsNone(final["turn"])
        self.assertIsNone(room.add_line("p2", Point(3, 2), Point(1, 2))[0])
        self.assertEqual(self.snapshot(room), final)

    def branched_table(self, limit=10, mode="limited"):
        room = self.table(mode, limit=limit, long_strokes=True)
        self.draw(room, "p1", (0, 0), (3, 0))
        self.draw(room, "p2", (-4, -1), (12, 1))
        self.draw(room, "p1", (3, 0), (3, 3))
        self.draw(room, "p2", (12, 1), (2, 1))
        self.draw(room, "p1", (3, 3), (0, 3))
        self.draw(room, "p2", (2, 1), (2, 2))
        self.draw(room, "p1", (0, 3), (0, 0))
        self.draw(room, "p2", (2, 2), (1, 2))
        self.draw(room, "p1", (0, 0), (-1, -1))  # 甲形成三叉，同时吃掉乙的第一段。
        self.assertEqual(self.snapshot(room)["room_state"], "STARTED")
        self.draw(room, "p2", (1, 2), (3, 1))
        return room

    def test_limited_scores_the_longest_branch_instead_of_joining_arms(self):
        final = self.snapshot(self.branched_table(limit=5))
        totals = Counter(line["owner_id"] for line in final["lines"])
        self.assertEqual(totals, {"p1": 4, "p2": 4})
        self.assertEqual(final["scores"], {"p1": 2, "p2": 4})
        self.assertEqual(final["winner_ids"], ["p2"])
        self.assertEqual(final["finish_reason"], "limited")
        self.assertEqual(final["move_count"], 10)
        self.assertEqual(final["room_state"], "FINISHED")

    def test_a_fork_with_a_loop_cannot_win_by_combining_arms(self):
        room = self.branched_table(mode="five")
        self.draw(room, "p1", (-1, -1), (-2, 0))
        self.draw(room, "p2", (3, 1), (2, 2))
        self.draw(room, "p1", (-2, 0), (-2, -2))
        self.draw(room, "p2", (2, 2), (4, 2))
        self.draw(room, "p1", (-2, -2), (-1, -1))
        board = self.snapshot(room)
        # 三角形可以绕一圈，不能从分岔点再接上别的支线。
        self.assertEqual(sum(line["owner_id"] == "p1" for line in board["lines"]), 7)
        self.assertEqual(board["scores"]["p1"], 3)
        self.assertEqual(board["room_state"], "STARTED")
        self.assertEqual(board["winner_ids"], [])

    def test_capturing_a_branch_restores_the_connection_through_the_point(self):
        room = self.branched_table()
        self.draw(room, "p1", (-1, -1), (-2, -2))
        self.assertEqual(self.snapshot(room)["scores"]["p1"], 2)

        self.draw(room, "p2", (3, 1), (-1, -3))
        self.assertEqual(self.snapshot(room)["scores"]["p1"], 4)

    def test_limited_finishes_after_every_seat_plays_and_can_end_tied(self):
        room = self.table("limited", limit=6)
        for step in range(6):
            self.draw(room, "p1", (step, 0), (step + 1, 0))
            self.assertEqual(self.snapshot(room)["room_state"], "STARTED")
            self.draw(room, "p2", (step, 1), (step + 1, 1))
        final = self.snapshot(room)
        self.assertEqual(final["room_state"], "FINISHED")
        self.assertCountEqual(final["winner_ids"], ["p1", "p2"])
        self.assertEqual(final["scores"], {"p1": 6, "p2": 6})

        room.rematch()
        fresh = self.snapshot(room)
        self.assertEqual(fresh["room_state"], "STARTED")
        self.assertEqual(fresh["turn"], "p1")
        self.assertEqual(fresh["move_count"], 0)
        self.assertEqual(fresh["scores"], {"p1": 0, "p2": 0})
        self.assertEqual(fresh["lines"], [])
        self.assertEqual(fresh["winner_ids"], [])
        self.assertIsNone(fresh["finish_reason"])
        for player in fresh["players"].values():
            self.assertIsNone(player["last_line_end"])

    def test_room_waits_for_all_seats_before_the_first_move(self):
        room = self.table(seats=3)
        before = self.snapshot(room)
        self.assertEqual(before["room_state"], "WAITING")
        self.assertIsNone(before["turn"])
        self.assertIsNone(room.add_line("p1", Point(0, 0), Point(1, 1))[0])
        self.assertEqual(self.snapshot(room), before)

        self.assertTrue(room.add_player(Player("丙", "p3", "#704990"))[0])
        self.draw(room, "p1", (0, 0), (1, 0))
        self.draw(room, "p2", (0, 1), (1, 1))
        self.draw(room, "p3", (0, 2), (1, 2))
        self.assertEqual(self.snapshot(room)["turn"], "p1")
        room.remove_player("p2")
        waiting = self.snapshot(room)
        self.assertEqual(waiting["room_state"], "WAITING")
        self.assertEqual(waiting["lines"], [])
        self.assertEqual(set(waiting["players"]), {"p1", "p3"})

    def test_bot_chooses_a_legal_capture_and_continues_from_its_tip(self):
        room = Room("table", "线棋", "five", 2)
        room.add_player(Player("甲", "p1", "#274b8b"))
        room.add_player(Player("AI 1", "bot", "#a64536", is_bot=True))
        original = self.draw(room, "p1", (0, 0), (3, 0))
        before = self.snapshot(room)

        start, end = choose_move(room, "bot")
        self.assertEqual(self.snapshot(room), before)
        self.assertIsNotNone(room.add_line("bot", start, end)[0])
        self.assertNotIn(original, room.lines)
        self.assertTrue(self.snapshot(room)["players"]["bot"]["is_bot"])

        self.draw(room, "p1", (3, 0), (4, 0))
        next_start, next_end = choose_move(room, "bot")
        self.assertEqual(next_start, end)
        self.assertIsNotNone(room.add_line("bot", next_start, next_end)[0])

    def test_stroke_limit_starts_at_three_grows_and_shrinks_on_actual_cuts(self):
        room = self.table()
        before = self.snapshot(room)
        self.assertEqual(before["players"]["p1"]["stroke_limit"], 3)
        self.assertEqual(before["players"]["p2"]["stroke_limit"], 3)
        # 横跨三格还多一格斜向偏移，按直线距离超过上限。
        self.assertIsNone(room.add_line("p1", Point(0, 0), Point(3, 1))[0])
        self.assertEqual(self.snapshot(room), before)
        self.draw(room, "p1", (0, 0), (2, 0))
        self.draw(room, "p2", (1, -1), (1, 1))
        self.assertEqual(room.players["p1"].stroke_limit, 4)
        self.assertEqual(room.players["p2"].stroke_limit, 3)

        previous_limit = self.draw(room, "p1", (2, 0), (-2, 0))
        self.assertIn(previous_limit, room.lines)
        self.assertEqual(room.lines[previous_limit].length, 4)
        self.assertEqual(room.players["p1"].stroke_limit, 3)
        self.assertEqual(room.players["p2"].stroke_limit, 4)
        room.rematch()
        self.assertEqual([p.stroke_limit for p in room.players.values()], [3, 3])

    def before_rescue(self):
        room = self.table(seats=3)
        room.add_player(Player("丙", "p3", "#704990"))
        self.draw(room, "p1", (-2, 0), (-1, 0))
        first = self.draw(room, "p2", (0, -1), (0, 1))
        later = self.draw(room, "p3", (1, -1), (1, 1))
        cutter = self.draw(room, "p1", (-1, 0), (2, 0))
        board = self.snapshot(room)
        pending = next(line for line in board["lines"] if line["id"] == later)
        self.assertNotIn(first, room.lines)
        self.assertTrue(pending["pending_cut"])
        self.assertEqual(board["scores"]["p3"], 1)
        self.assertEqual(board["players"]["p3"]["stroke_limit"], 3)
        return room, cutter, later

    def test_pending_line_is_cut_only_on_the_cutters_turn(self):
        room, _, later = self.before_rescue()
        self.draw(room, "p2", (0, 1), (0, 2))
        self.assertIn(later, room.lines)
        self.assertEqual(self.snapshot(room)["turn"], "p3")
        self.assertEqual(self.snapshot(room)["scores"]["p3"], 1)
        self.draw(room, "p3", (1, 1), (1, 2))
        board = self.snapshot(room)
        self.assertNotIn(later, room.lines)
        self.assertEqual(board["turn"], "p1")
        self.assertEqual(board["turn_cuts"], [{"owner_id": "p3", "cutter_id": "p1"}])
        self.assertEqual(board["scores"]["p3"], 1)
        self.assertEqual(board["players"]["p3"]["stroke_limit"], 4)

    def test_target_owner_can_save_its_line_on_the_intervening_turn(self):
        room, cutter, later = self.before_rescue()
        self.draw(room, "p2", (0, 1), (0, 2))
        self.draw(room, "p3", (1, 1), (0, -1))
        final = self.snapshot(room)
        self.assertEqual(final["turn"], "p1")
        self.assertNotIn(cutter, room.lines)
        self.assertIn(later, room.lines)
        self.assertFalse(next(line for line in final["lines"] if line["id"] == later)["pending_cut"])
        self.assertEqual(final["turn_cuts"], [])

    def test_cutting_the_source_saves_later_lines(self):
        room, cutter, later = self.before_rescue()
        self.draw(room, "p2", (0, 1), (0, -1))
        board = self.snapshot(room)
        saved = next(line for line in board["lines"] if line["id"] == later)
        self.assertNotIn(cutter, room.lines)
        self.assertFalse(saved["pending_cut"])
        self.assertEqual(board["turn"], "p3")
        self.assertEqual(board["turn_cuts"], [])
        self.assertEqual(board["scores"]["p3"], 1)
        self.assertEqual(board["players"]["p3"]["stroke_limit"], 3)
        self.assertEqual(board["players"]["p1"]["stroke_limit"], 4)

    def test_no_legal_grid_direction_skips_one_turn(self):
        room = self.table()
        room.players["p2"].last_line_end = Point(0, 0)
        for x, y in [(1, 0), (0, 1), (1, 1), (1, -1), (2, 1), (2, -1), (1, 2), (1, -2)]:
            old = LineSegment(Point(-x, -y), Point(x, y), "#a64536", "p2")
            room.lines[old.id] = old
        self.draw(room, "p1", (10, 10), (11, 10))
        board = self.snapshot(room)
        self.assertEqual(board["turn"], "p1")
        self.assertEqual(board["move_count"], 2)
        self.assertEqual(board["skipped_ids"], ["p2"])

    def test_three_hits_wait_for_two_returns_to_the_cutter(self):
        room = self.table("limited", long_strokes=True)
        left = self.draw(room, "p1", (0, -2), (0, 2))
        self.draw(room, "p2", (8, 0), (7, 0))
        self.draw(room, "p1", (0, 2), (2, 2))
        self.draw(room, "p2", (7, 0), (6, 0))
        middle = self.draw(room, "p1", (2, 2), (2, -2))
        self.draw(room, "p2", (6, 0), (5, 0))
        self.draw(room, "p1", (2, -2), (4, -2))
        self.draw(room, "p2", (5, 0), (5, 1))
        right = self.draw(room, "p1", (4, -2), (4, 2))
        self.draw(room, "p2", (5, 1), (-1, 1))

        board = self.snapshot(room)
        self.assertNotIn(right, room.lines)  # 按切线方向先碰到右边。
        self.assertIn(middle, room.lines)  # 受切的一方先走完这一手。
        self.assertTrue(next(line for line in board["lines"] if line["id"] == left)["pending_cut"])
        self.draw(room, "p1", (4, 2), (4, 3))
        self.assertNotIn(middle, room.lines)  # 回到乙才切中间一段。
        self.assertIn(left, room.lines)
        self.draw(room, "p2", (-1, 1), (-1, 2))
        self.assertIn(left, room.lines)
        self.draw(room, "p1", (4, 3), (5, 3))
        self.assertNotIn(left, room.lines)
