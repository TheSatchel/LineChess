from backend.rules.standard import FiveLineRule, LimitedMovesRule


class RuleManager:
    def __init__(self):
        self.rules = {rule.id: rule for rule in (FiveLineRule(), LimitedMovesRule())}

    def get_rule(self, rule_id):
        return self.rules.get(rule_id)

    def get_all_rules(self):
        return list(self.rules.values())


rule_manager = RuleManager()
