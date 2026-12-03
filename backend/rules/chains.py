from collections import defaultdict


def longest_chain(lines):
    """在同一位棋手的存活线段中计分，分岔点是每条支线的终点。"""
    incident = defaultdict(list)
    neighbors = {}
    for line in lines:
        incident[line.start].append(line.id)
        incident[line.end].append(line.id)
        neighbors[line.id] = []

    # 只有恰好两段相接的端点能继续走，转弯或闭环都允许。
    for adjacent in incident.values():
        if len(adjacent) == 2:
            first, second = adjacent
            neighbors[first].append(second)
            neighbors[second].append(first)

    remaining = set(neighbors)
    best = 0
    while remaining:
        chain = [remaining.pop()]
        for line_id in chain:
            for next_id in neighbors[line_id]:
                if next_id in remaining:
                    remaining.remove(next_id)
                    chain.append(next_id)
        best = max(best, len(chain))
    return best
